FROM node:20-slim

# git: a core Baileys dep (libsignal) installs from a git URL.
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install deps first for layer caching.
# --omit=optional skips Baileys' media extras (sharp/jimp/link-preview) we don't
# need for text-only sends, avoiding native builds.
COPY package.json ./
RUN npm install --omit=dev --omit=optional --no-audit --no-fund

# App code
COPY index.js ./

# Auth state persists here (mount a volume)
ENV AUTH_DIR=/app/auth
VOLUME /app/auth

EXPOSE 3000

CMD ["node", "index.js"]
