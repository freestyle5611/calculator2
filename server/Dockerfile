FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV APP_SECRET_KEY=change-this-before-production
ENV SESSION_SECONDS=43200
ENV RATE_LIMIT_PER_MINUTE=20
EXPOSE 8000
CMD ["fastapi", "run", "main.py", "--host", "0.0.0.0", "--port", "8000"]
