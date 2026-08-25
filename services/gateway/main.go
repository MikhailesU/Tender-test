package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/go-chi/chi/v5"
	"github.com/go-chi/chi/v5/middleware"
	"github.com/golang-jwt/jwt/v5"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/redis/go-redis/v9"
	"golang.org/x/crypto/bcrypt"
)

type config struct {
	databaseURL     string
	redisURL        string
	jwtSecret       []byte
	accessMinutes   int
	refreshDays     int
	rateLimit       int
	rateWindow      int
	coreURL         string
	summarizerURL   string
	classifierURL   string
	ragURL          string
	scraperURL      string
}

type Claims struct {
	UserID    int64  `json:"uid"`
	CompanyID int64  `json:"cid"`
	Email     string `json:"email"`
	Role      string `json:"role"`
	jwt.RegisteredClaims
}

type Server struct {
	cfg   config
	db    *pgxpool.Pool
	rdb   *redis.Client
	http  *http.Client
}

func env(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func envInt(key string, fallback int) int {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return fallback
}

func loadConfig() config {
	return config{
		databaseURL:   env("DATABASE_URL", "postgres://tenderpilot:tenderpilot_secret@postgres:5432/tenderpilot?sslmode=disable"),
		redisURL:      env("REDIS_URL", "redis://redis:6379/0"),
		jwtSecret:     []byte(env("JWT_SECRET", "change-me-to-a-long-random-string")),
		accessMinutes: envInt("JWT_ACCESS_MINUTES", 15),
		refreshDays:   envInt("JWT_REFRESH_DAYS", 7),
		rateLimit:     envInt("RATE_LIMIT", 5),
		rateWindow:    envInt("RATE_WINDOW", 60),
		coreURL:       env("CORE_URL", "http://core:8000"),
		summarizerURL: env("SUMMARIZER_URL", "http://summarizer:8000"),
		classifierURL: env("CLASSIFIER_URL", "http://classifier:8000"),
		ragURL:        env("RAG_URL", "http://rag:8000"),
		scraperURL:    env("SCRAPER_URL", "http://scraper:8000"),
	}
}

func main() {
	cfg := loadConfig()
	ctx := context.Background()

	db, err := pgxpool.New(ctx, cfg.databaseURL)
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()

	opt, err := redis.ParseURL(cfg.redisURL)
	if err != nil {
		log.Fatal(err)
	}
	rdb := redis.NewClient(opt)
	if err := rdb.Ping(ctx).Err(); err != nil {
		log.Fatal(err)
	}

	s := &Server{
		cfg: cfg,
		db:  db,
		rdb: rdb,
		http: &http.Client{Timeout: 180 * time.Second},
	}

	r := chi.NewRouter()
	r.Use(middleware.RequestID)
	r.Use(middleware.RealIP)
	r.Use(middleware.Recoverer)
	r.Use(cors)

	r.Get("/health", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})

	r.Post("/api/auth/login", s.handleLogin)
	r.Post("/api/auth/refresh", s.handleRefresh)
	r.Post("/api/auth/logout", s.handleLogout)

	coreProxy := s.routeByPrefix(map[string]string{
		"/api/v1/scraper": cfg.scraperURL,
	}, cfg.coreURL)
	aiProxy := http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		path := req.URL.Path
		switch {
		case path == "/api/ai/summarize" || strings.HasPrefix(path, "/api/ai/summarize/"):
			s.proxy(cfg.summarizerURL).ServeHTTP(w, req)
		case path == "/api/ai/classify" || strings.HasPrefix(path, "/api/ai/classify/"):
			s.proxy(cfg.classifierURL).ServeHTTP(w, req)
		case path == "/api/ai/rag" || strings.HasPrefix(path, "/api/ai/rag/"):
			s.proxy(cfg.ragURL).ServeHTTP(w, req)
		default:
			writeJSON(w, http.StatusNotFound, map[string]string{"detail": "неизвестный ИИ-маршрут"})
		}
	})

	r.Group(func(r chi.Router) {
		r.Use(s.jwtAuth)
		r.Get("/api/auth/me", s.handleMe)
		r.Handle("/api/v1", coreProxy)
		r.Handle("/api/v1/*", coreProxy)
	})

	r.Group(func(r chi.Router) {
		r.Use(s.jwtAuth)
		r.Use(s.apiKeyAndLimit)
		r.Handle("/api/ai", aiProxy)
		r.Handle("/api/ai/*", aiProxy)
	})

	log.Println("gateway listening on :8080")
	log.Fatal(http.ListenAndServe(":8080", r))
}

func cors(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Access-Control-Allow-Origin", r.Header.Get("Origin"))
		w.Header().Set("Vary", "Origin")
		w.Header().Set("Access-Control-Allow-Credentials", "true")
		w.Header().Set("Access-Control-Allow-Headers", "Authorization, Content-Type, X-API-Key")
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		next.ServeHTTP(w, r)
	})
}

type loginReq struct {
	Email    string `json:"email"`
	Password string `json:"password"`
}

func (s *Server) handleLogin(w http.ResponseWriter, r *http.Request) {
	var req loginReq
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]string{"detail": "некорректное тело запроса"})
		return
	}
	var (
		userID      int64
		companyID   int64
		hash        string
		fullName    string
		role        string
		companyName string
	)
	err := s.db.QueryRow(r.Context(), `
		SELECT u.id, u.company_id, u.password_hash, u.full_name, u.role::text, c.name
		FROM users u JOIN companies c ON c.id = u.company_id
		WHERE lower(u.email) = lower($1)
	`, strings.TrimSpace(req.Email)).Scan(&userID, &companyID, &hash, &fullName, &role, &companyName)
	if err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "неверный email или пароль"})
			return
		}
		writeJSON(w, http.StatusInternalServerError, map[string]string{"detail": "ошибка БД"})
		return
	}
	if bcrypt.CompareHashAndPassword([]byte(hash), []byte(req.Password)) != nil {
		writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "неверный email или пароль"})
		return
	}
	access, refresh, err := s.issueTokens(userID, companyID, req.Email, role)
	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{"detail": "не удалось выдать токен"})
		return
	}
	s.setRefreshCookie(w, refresh)
	writeJSON(w, http.StatusOK, map[string]any{
		"access_token": access,
		"user": map[string]any{
			"id": userID, "email": req.Email, "full_name": fullName, "role": role,
			"company_id": companyID, "company_name": companyName,
		},
	})
}

func (s *Server) handleRefresh(w http.ResponseWriter, r *http.Request) {
	cookie, err := r.Cookie("refresh_token")
	if err != nil || cookie.Value == "" {
		writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "нет refresh-токена"})
		return
	}
	claims, err := s.parseToken(cookie.Value)
	if err != nil || claims.Subject != "refresh" {
		writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "refresh-токен недействителен"})
		return
	}
	ok, _ := s.rdb.Get(r.Context(), "refresh:"+claims.ID).Result()
	if ok == "" {
		writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "сессия отозвана"})
		return
	}
	_ = s.rdb.Del(r.Context(), "refresh:"+claims.ID).Err()
	access, refresh, err := s.issueTokens(claims.UserID, claims.CompanyID, claims.Email, claims.Role)
	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{"detail": "не удалось обновить токен"})
		return
	}
	s.setRefreshCookie(w, refresh)
	writeJSON(w, http.StatusOK, map[string]any{"access_token": access})
}

func (s *Server) handleLogout(w http.ResponseWriter, r *http.Request) {
	if cookie, err := r.Cookie("refresh_token"); err == nil {
		if claims, err := s.parseToken(cookie.Value); err == nil {
			_ = s.rdb.Del(r.Context(), "refresh:"+claims.ID).Err()
		}
	}
	http.SetCookie(w, &http.Cookie{
		Name: "refresh_token", Value: "", Path: "/", MaxAge: -1, HttpOnly: true, SameSite: http.SameSiteLaxMode,
	})
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

func (s *Server) handleMe(w http.ResponseWriter, r *http.Request) {
	c := claimsFrom(r)
	var fullName, companyName string
	_ = s.db.QueryRow(r.Context(), `
		SELECT u.full_name, c.name FROM users u JOIN companies c ON c.id = u.company_id WHERE u.id = $1
	`, c.UserID).Scan(&fullName, &companyName)
	writeJSON(w, http.StatusOK, map[string]any{
		"id": c.UserID, "email": c.Email, "full_name": fullName, "role": c.Role,
		"company_id": c.CompanyID, "company_name": companyName,
	})
}

func (s *Server) jwtAuth(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		header := r.Header.Get("Authorization")
		if !strings.HasPrefix(header, "Bearer ") {
			writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "нужен Bearer-токен"})
			return
		}
		claims, err := s.parseToken(strings.TrimPrefix(header, "Bearer "))
		if err != nil || claims.Subject != "access" {
			writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "токен недействителен"})
			return
		}
		ctx := context.WithValue(r.Context(), claimsKey{}, claims)
		next.ServeHTTP(w, r.WithContext(ctx))
	})
}

func (s *Server) apiKeyAndLimit(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		key := strings.TrimSpace(r.Header.Get("X-API-Key"))
		if key == "" {
			writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "нужен заголовок X-API-Key"})
			return
		}
		c := claimsFrom(r)
		sum := sha256.Sum256([]byte(key))
		hash := hex.EncodeToString(sum[:])

		var keyID, companyID int64
		err := s.db.QueryRow(r.Context(), `
			SELECT id, company_id FROM api_keys
			WHERE key_hash = $1 AND revoked_at IS NULL
		`, hash).Scan(&keyID, &companyID)
		if err != nil {
			writeJSON(w, http.StatusUnauthorized, map[string]string{"detail": "API-ключ недействителен"})
			return
		}
		if companyID != c.CompanyID {
			writeJSON(w, http.StatusForbidden, map[string]string{"detail": "ключ принадлежит другой компании"})
			return
		}

		retry, limited, err := s.hitLimit(r.Context(), keyID)
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"detail": "ошибка лимитера"})
			return
		}
		if limited {
			w.Header().Set("Retry-After", strconv.Itoa(retry))
			writeJSON(w, http.StatusTooManyRequests, map[string]any{
				"detail":      "превышен лимит: не более 5 запросов в минуту",
				"retry_after": retry,
			})
			return
		}
		next.ServeHTTP(w, r)
	})
}

func (s *Server) hitLimit(ctx context.Context, keyID int64) (retry int, limited bool, err error) {
	now := time.Now()
	window := time.Duration(s.cfg.rateWindow) * time.Second
	zkey := "rl:" + strconv.FormatInt(keyID, 10)
	member := strconv.FormatInt(now.UnixNano(), 10)
	pipe := s.rdb.TxPipeline()
	pipe.ZRemRangeByScore(ctx, zkey, "0", strconv.FormatInt(now.Add(-window).UnixNano(), 10))
	pipe.ZAdd(ctx, zkey, redis.Z{Score: float64(now.UnixNano()), Member: member})
	count := pipe.ZCard(ctx, zkey)
	pipe.Expire(ctx, zkey, window+time.Second)
	if _, err = pipe.Exec(ctx); err != nil {
		return 0, false, err
	}
	if count.Val() > int64(s.cfg.rateLimit) {
		oldest, e := s.rdb.ZRangeWithScores(ctx, zkey, 0, 0).Result()
		retry = s.cfg.rateWindow
		if e == nil && len(oldest) > 0 {
			elapsed := now.UnixNano() - int64(oldest[0].Score)
			left := s.cfg.rateWindow - int(time.Duration(elapsed)/time.Second)
			if left > 0 {
				retry = left
			}
		}
		return retry, true, nil
	}
	return 0, false, nil
}

func (s *Server) routeByPrefix(prefixes map[string]string, fallback string) http.Handler {
	proxies := map[string]http.Handler{}
	for prefix, target := range prefixes {
		proxies[prefix] = s.proxy(target)
	}
	fb := s.proxy(fallback)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		for prefix, h := range proxies {
			if r.URL.Path == prefix || strings.HasPrefix(r.URL.Path, prefix+"/") {
				h.ServeHTTP(w, r)
				return
			}
		}
		fb.ServeHTTP(w, r)
	})
}

func (s *Server) proxy(target string) http.Handler {
	u, err := url.Parse(target)
	if err != nil {
		log.Fatal(err)
	}
	p := httputil.NewSingleHostReverseProxy(u)
	p.FlushInterval = 100 * time.Millisecond
	p.Transport = &http.Transport{
		Proxy: http.ProxyFromEnvironment,
		DialContext: (&net.Dialer{Timeout: 10 * time.Second, KeepAlive: 30 * time.Second}).DialContext,
		ForceAttemptHTTP2:     true,
		MaxIdleConns:          100,
		IdleConnTimeout:       90 * time.Second,
		TLSHandshakeTimeout:   10 * time.Second,
		ExpectContinueTimeout: 1 * time.Second,
		ResponseHeaderTimeout: 180 * time.Second,
	}
	original := p.Director
	p.Director = func(req *http.Request) {
		original(req)
		req.Host = u.Host
		req.Header.Del("X-User-Id")
		req.Header.Del("X-Company-Id")
		if c, ok := req.Context().Value(claimsKey{}).(*Claims); ok && c != nil {
			req.Header.Set("X-User-Id", strconv.FormatInt(c.UserID, 10))
			req.Header.Set("X-Company-Id", strconv.FormatInt(c.CompanyID, 10))
			req.Header.Set("X-User-Email", c.Email)
			req.Header.Set("X-User-Role", c.Role)
		}
	}
	p.ErrorHandler = func(w http.ResponseWriter, _ *http.Request, err error) {
		log.Println("proxy error:", err)
		writeJSON(w, http.StatusBadGateway, map[string]string{"detail": "сервис временно недоступен"})
	}
	return p
}

type claimsKey struct{}

func claimsFrom(r *http.Request) *Claims {
	c, _ := r.Context().Value(claimsKey{}).(*Claims)
	return c
}

func (s *Server) issueTokens(userID, companyID int64, email, role string) (access, refresh string, err error) {
	now := time.Now()
	access, err = s.sign(Claims{
		UserID: userID, CompanyID: companyID, Email: email, Role: role,
		RegisteredClaims: jwt.RegisteredClaims{
			Subject:   "access",
			ID:        strconv.FormatInt(now.UnixNano(), 10) + "-a",
			IssuedAt:  jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(time.Duration(s.cfg.accessMinutes) * time.Minute)),
		},
	})
	if err != nil {
		return "", "", err
	}
	jti := strconv.FormatInt(now.UnixNano(), 10) + "-r"
	refresh, err = s.sign(Claims{
		UserID: userID, CompanyID: companyID, Email: email, Role: role,
		RegisteredClaims: jwt.RegisteredClaims{
			Subject:   "refresh",
			ID:        jti,
			IssuedAt:  jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(time.Duration(s.cfg.refreshDays) * 24 * time.Hour)),
		},
	})
	if err != nil {
		return "", "", err
	}
	ttl := time.Duration(s.cfg.refreshDays) * 24 * time.Hour
	if err := s.rdb.Set(context.Background(), "refresh:"+jti, userID, ttl).Err(); err != nil {
		return "", "", err
	}
	return access, refresh, nil
}

func (s *Server) sign(c Claims) (string, error) {
	t := jwt.NewWithClaims(jwt.SigningMethodHS256, c)
	return t.SignedString(s.cfg.jwtSecret)
}

func (s *Server) parseToken(raw string) (*Claims, error) {
	t, err := jwt.ParseWithClaims(raw, &Claims{}, func(t *jwt.Token) (any, error) {
		return s.cfg.jwtSecret, nil
	})
	if err != nil {
		return nil, err
	}
	c, ok := t.Claims.(*Claims)
	if !ok || !t.Valid {
		return nil, errors.New("invalid")
	}
	return c, nil
}

func (s *Server) setRefreshCookie(w http.ResponseWriter, token string) {
	http.SetCookie(w, &http.Cookie{
		Name:     "refresh_token",
		Value:    token,
		Path:     "/api/auth",
		HttpOnly: true,
		SameSite: http.SameSiteLaxMode,
		MaxAge:   s.cfg.refreshDays * 24 * 3600,
	})
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
