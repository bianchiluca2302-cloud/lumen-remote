"""Costruisce lo zip da inviare: release/Lumen-Remote-Installer-<versione>.zip

Contiene: Installa-Lumen.bat, install.ps1, la wheel di Lumen e LEGGIMI.txt.
Uso:  python tools/make_release.py
"""

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from lumen_remote import __version__  # noqa: E402

README = """LUMEN REMOTE - controlla il tuo PC dal telefono
================================================

INSTALLAZIONE (2 minuti)
1. Estrai questo zip in una cartella qualsiasi.
2. Doppio clic su  Installa-Lumen.bat
3. Leggi cosa verra' installato e premi S per procedere. Windows chiedera' il permesso di
   amministratore una volta sola.
4. Quando si apre il browser accedi a Tailscale (account gratuito su tailscale.com).
5. Annota la password mostrata alla fine. Se la perdi, sul PC la rivedi dal menu Start
   ("Lumen Remote - Mostra password") oppure con  lumen password --show
6. Sul telefono installa Tailscale, accedi con lo STESSO account e apri l'indirizzo mostrato
   (con il codice QR). Aggiungi la pagina alla Home per usarla come app.

Sul PC, vicino all'orologio, compare l'icona di Lumen (verde = collegato, giallo = pronto, rosso = non
raggiungibile). Un clic apre il pannello: chi e' collegato, il QR per il telefono, password, impostazioni,
aggiornamenti. Se la chiudi, la ritrovi nel menu Start ("Lumen Remote").

Su iPhone, per avere lo schermo intero senza la barra di Safari: Condividi > Aggiungi alla schermata Home.

Ogni installazione genera una password diversa. Per cambiarla: apri un terminale e scrivi
    lumen password

SE L'ICONA O IL PANNELLO NON CI SONO, o "Mostra password" dice che non c'e' nessuna password:
doppio clic su  Ripara-Lumen.bat  (dal tuo account, non "come amministratore"). Controlla Tailscale,
chiede se avviare Lumen all'accensione del PC, reinstalla, sistema la password e avvia l'icona.

SE `lumen doctor` DICE "servizio Lumen: stopped" (il telefono non apre la pagina):
doppio clic su  Ripara-Servizio.bat  e conferma la finestra di amministratore.

Se qualcosa non funziona:   lumen doctor
Per rimuovere tutto:        lumen service uninstall

Cosa fa e cosa no: vedi https://github.com/bianchiluca2302-cloud/lumen-remote (licenza MIT, codice aperto).
Funziona solo su Windows 10/11. Non serve nessun altro dispositivo oltre a PC e telefono.
"""


def main() -> None:
    dist = ROOT / "dist"
    shutil.rmtree(dist, ignore_errors=True)
    shutil.rmtree(ROOT / "build", ignore_errors=True)  # moduli rimossi dal sorgente finirebbero nella wheel
    subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir", str(dist)], cwd=ROOT, check=True)
    wheel = next(dist.glob("lumen_remote-*.whl"))
    out_dir = ROOT / "release"
    out_dir.mkdir(exist_ok=True)
    target = out_dir / f"Lumen-Remote-Installer-{__version__}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "Installa-Lumen.bat", "Installa-Lumen.bat")
        z.write(ROOT / "install.ps1", "install.ps1")
        z.write(ROOT / "Ripara-Lumen.bat", "Ripara-Lumen.bat")
        z.write(ROOT / "ripara.ps1", "ripara.ps1")
        z.write(ROOT / "Ripara-Servizio.bat", "Ripara-Servizio.bat")
        z.write(ROOT / "ripara-servizio.ps1", "ripara-servizio.ps1")
        z.write(ROOT / "diagnosi.ps1", "diagnosi.ps1")
        z.write(wheel, wheel.name)
        z.write(ROOT / "LICENSE", "LICENSE")
        z.writestr("LEGGIMI.txt", README.replace("\n", "\r\n"))
    print(f"Creato {target} ({target.stat().st_size // 1024} KB)")

    # File da allegare alla release GitHub: il pulsante "Aggiorna" del telefono scarica la wheel
    # e la installa solo se lo SHA-256 coincide.
    wheel_out = out_dir / wheel.name
    shutil.copy2(wheel, wheel_out)
    digest = hashlib.sha256(wheel_out.read_bytes()).hexdigest()
    (out_dir / (wheel.name + ".sha256")).write_text(f"{digest}  {wheel.name}\n", encoding="ascii")
    print(f"Per la release GitHub (tag v{__version__}): {wheel_out.name} e {wheel_out.name}.sha256 e lo zip")


if __name__ == "__main__":
    main()
