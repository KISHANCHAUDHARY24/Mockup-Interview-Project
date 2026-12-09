# Production image for InterviewAI (Django + Gunicorn)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# FFmpeg is needed by pydub to convert recorded audio answers
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Collect CSS/JS for WhiteNoise. The key here is a build-time dummy, never used at runtime.
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput

# Run as a non-root user
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# Apply migrations, then start Gunicorn. Hosts like Render set $PORT.
# JSON form + exec so Gunicorn receives stop signals (graceful shutdown); sh -c expands $PORT.
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn interview.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-3} --timeout 120 --access-logfile -"]
