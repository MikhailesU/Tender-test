FROM golang:1.22-bookworm AS build
WORKDIR /src
COPY go.mod main.go ./
RUN go mod tidy && CGO_ENABLED=0 GOOS=linux go build -o /gateway .

FROM alpine:3.20
RUN apk add --no-cache ca-certificates wget
COPY --from=build /gateway /usr/local/bin/gateway
EXPOSE 8080
USER nobody
CMD ["gateway"]
