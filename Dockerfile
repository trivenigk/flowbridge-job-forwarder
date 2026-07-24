FROM python:3.11-slim

# No Chrome / Xvfb / VNC — WhatsApp sending lives in the wa-service container
# (Node + Baileys). This image only runs the Python agent.

WORKDIR /app

# Install Python dependencies
COPY agent/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy agent code
COPY agent/ .
COPY setup/ /app/setup/
COPY .env .

CMD ["python", "main.py"]
