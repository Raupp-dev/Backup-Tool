FROM python:3.12-slim

# Instala dependências + unzip para rclone
RUN apt-get update && apt-get install -y \
    bash curl jq unzip \
    && curl https://rclone.org/install.sh | bash \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 5000

ARG RCLONE_VERSION=1.68.2
RUN curl -fsSL "https://github.com/rclone/rclone/releases/download/v${RCLONE_VERSION}/rclone-v${RCLONE_VERSION}-linux-amd64.deb" \
    -o /tmp/rclone.deb \
    && dpkg -i /tmp/rclone.deb \
    && rm /tmp/rclone.deb
    
CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:5000", \
     "--workers", "1", "--worker-class", "gthread", "--threads", "4", \
     "--timeout", "120"]
