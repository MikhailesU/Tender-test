FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    || (sed -i '/faiss-cpu/d' requirements.txt && pip install --no-cache-dir -r requirements.txt)
COPY app ./app
COPY sample_reglament.txt ./sample_reglament.txt
RUN mkdir -p /data/faiss
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
