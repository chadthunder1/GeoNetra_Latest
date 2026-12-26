#!/usr/bin/env bash
# Runs ON THE RASPBERRY PI 4. Installs dependencies into a virtual
# environment and writes a run script. Safe to run more than once.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
echo "==> installing into $(pwd)"

# Pi OS Bookworm marks the system Python as externally managed, so a venv is
# the clean path. --system-site-packages lets it reuse anything already
# installed by apt instead of rebuilding it.
if [[ ! -d venv ]]; then
  echo "==> creating venv"
  python3 -m venv --system-site-packages venv
fi

echo "==> python packages"
./venv/bin/pip install --quiet --upgrade pip
./venv/bin/pip install --quiet fastapi "uvicorn[standard]" websockets

cat > run.sh <<'EOF'
#!/usr/bin/env bash
cd "$(dirname "${BASH_SOURCE[0]}")"
exec ./venv/bin/python gs_server.py "$@"
EOF
chmod +x run.sh

cat > run_sim.sh <<'EOF'
#!/usr/bin/env bash
cd "$(dirname "${BASH_SOURCE[0]}")"
GN_SIM=1 exec ./venv/bin/python gs_server.py --port 8001 "$@"
EOF
chmod +x run_sim.sh

echo
echo "installed. from ~/geonetra on the Pi:"
echo "    ./run.sh            start the ground station"
echo "    ./run_sim.sh        run isolated simulation on port 8001"
echo
echo "to have it start on boot instead:"
echo "    ./install_on_pi.sh --service"

if [[ "${1:-}" == "--service" ]]; then
  UNIT=/etc/systemd/system/geonetra.service
  echo "==> installing $UNIT"
  sudo tee "$UNIT" >/dev/null <<EOF
[Unit]
Description=GeoNetra ground station
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$(whoami)
WorkingDirectory=$(pwd)
ExecStart=$(pwd)/venv/bin/python $(pwd)/gs_server.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
  sudo systemctl daemon-reload
  sudo systemctl enable --now geonetra.service
  echo
  echo "service running. useful commands:"
  echo "    systemctl status geonetra"
  echo "    journalctl -u geonetra -f"
  echo "    sudo systemctl restart geonetra"
fi
