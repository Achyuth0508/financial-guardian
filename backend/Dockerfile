FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app

COPY pyproject.toml ./
# Install dependencies only (the source is bind-mounted in development).
RUN pip install --no-cache-dir --upgrade pip \
 && python -c "import tomllib;d=tomllib.load(open('pyproject.toml','rb'))['project'];print('\n'.join(d['dependencies']+d['optional-dependencies']['dev']))" > /tmp/req.txt \
 && pip install --no-cache-dir -r /tmp/req.txt

COPY . .

RUN useradd --create-home appuser && mkdir -p /data/storage && chown appuser /data/storage
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
