FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV DB_PATH=/data/produtos.db
RUN mkdir -p /data /app/static/uploads

# NOVO: usuário comum (uid 1000), dono das pastas onde o app grava
RUN useradd --uid 1000 --no-create-home appuser \
    && chown -R appuser:appuser /data /app/static/uploads

# NOVO: a partir daqui, tudo roda como appuser (não mais como root)
USER appuser

EXPOSE 5000
CMD ["gunicorn", "-b", "0.0.0.0:5000", "wsgi:app"]