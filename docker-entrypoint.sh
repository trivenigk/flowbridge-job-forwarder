#!/bin/bash
set -e

# Clean stale Xvfb lock from prior crashed instance
rm -f /tmp/.X99-lock /tmp/.X11-unix/X99

# Kill any orphan Xvfb/x11vnc processes
pkill -f "Xvfb :99" 2>/dev/null || true
pkill -f "x11vnc" 2>/dev/null || true
sleep 1

# Start virtual display (Xvfb)
export DISPLAY=:99
Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp &
sleep 2

# Start VNC server on port 5900 (native RFB for viewers)
x11vnc -display :99 -forever -nopw -shared -rfbport 5900 &
sleep 1

# Start noVNC web frontend on port 6080 (browser-based)
websockify --web=/usr/share/novnc 6080 localhost:5900 &
sleep 1

echo "=========================================="
echo "  Virtual display started on :99"
echo "  VNC viewer app:   localhost:5900 (no password)"
echo "  Browser noVNC:    http://localhost:6080/vnc.html"
echo "=========================================="
echo "Starting Job Forwarder Agent..."

# Run the agent
exec python main.py
