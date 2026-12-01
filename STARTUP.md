# Start EvolutionX on Windows

1. Install Python 3.11 or newer and Node.js LTS with npm. Make sure Python is available as `python.exe` or `py.exe` in PowerShell. The project was verified with Python 3.13 and Node.js 26.
2. Open PowerShell in the project folder. If you still need a local copy, run:

   ```powershell
   git clone https://github.com/devanshthukral04/Evolution-X.git
   Set-Location Evolution-X
   ```

3. Run setup once, and again if the project dependencies change. It creates a local Python environment in `.venv` and installs the locked frontend dependencies.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
   ```

4. Start the frontend and backend together.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
   ```

5. Open [EvolutionX](http://127.0.0.1:3000) and select **Quick Start** to launch the Genesis ecosystem. Press **Enter** or **Ctrl+C** in the launch terminal to stop both services.

The frontend uses port 3000 and the API uses port 8000. If either port is already in use, set `EVOLUTIONX_FRONTEND_PORT` and `EVOLUTIONX_BACKEND_PORT` in PowerShell before starting, then open the frontend on its configured port.

Saved worlds are stored in `data/worlds.sqlite3`. Training and experiment outputs are generated locally under `experiments/results/`.

See the [simulation and training commands](docs/ALGORITHMS.md#headless-simulation) and [verification guide](docs/VALIDATION.md#web-verification) for advanced usage.
