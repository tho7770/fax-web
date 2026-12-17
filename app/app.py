import glob
import json
import os
import re
import subprocess
import time
from flask import Flask, request, render_template_string, redirect, url_for

app = Flask(__name__)
STATUS_DIR = "/spool/status"
FAX_DIR = "/spool/fax"

HTML = """
<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  {% if has_pending %}<meta http-equiv="refresh" content="5">{% endif %}
  <title>FRITZ!Box Fax-Server</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 900px; margin: 3rem auto; padding: 0 1.5rem; background: #f8fafc; color: #0f172a; }
    .card { background: white; padding: 2rem; border-radius: 12px; box-shadow: 0 4px 12px rgba(0,0,0,0.08); margin-bottom: 1.5rem; overflow-x: auto; }
    .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; flex-wrap: wrap; gap: 0.5rem; }
    h2, h3 { margin: 0; color: #0066cc; }
    h3 { margin-bottom: 1rem; }
    label { display: block; margin-top: 1rem; font-weight: 600; font-size: 0.9rem; }
    input[type="text"], input[type="file"] { width: 100%; padding: 0.6rem; margin-top: 0.4rem; border: 1px solid #cbd5e1; border-radius: 6px; box-sizing: border-box; }
    button.submit-btn { margin-top: 1.5rem; width: 100%; padding: 0.8rem; background: #0066cc; color: white; border: none; border-radius: 6px; font-size: 1rem; font-weight: 600; cursor: pointer; }
    button.submit-btn:hover { background: #0052a3; }
    .del-btn { background: none; border: none; color: #94a3b8; font-size: 1rem; cursor: pointer; padding: 0.2rem 0.5rem; border-radius: 4px; }
    .del-btn:hover { background: #fee2e2; color: #991b1b; }
    table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
    th, td { text-align: left; padding: 0.75rem 0.6rem; border-bottom: 1px solid #e2e8f0; vertical-align: middle; }
    .nowrap { white-space: nowrap; }
    .badge { padding: 0.25rem 0.65rem; border-radius: 999px; font-weight: 600; font-size: 0.8rem; display: inline-block; white-space: nowrap; }
    .ok { background: #dcfce7; color: #166534; }
    .err { background: #fee2e2; color: #991b1b; }
    .wait { background: #fef9c3; color: #854d0e; }
  </style>
</head>
<body>
  <div class="card">
    <div class="header">
      <h2>FRITZ!Box Fax senden</h2>
      {% if is_registered %}
        <span class="badge ok">● FRITZ!Box verbunden</span>
      {% else %}
        <span class="badge err">● Nicht registriert</span>
      {% endif %}
    </div>
    <form method="post" enctype="multipart/form-data">
      <label>Empfänger-Faxnummer</label>
      <input type="text" name="number" placeholder="z. B. 04411234567" required>
      <label>PDF-Dokument auswählen</label>
      <input type="file" name="pdf" accept="application/pdf" required>
      <button type="submit" class="submit-btn">Fax jetzt absenden</button>
    </form>
  </div>

  <div class="card">
    <h3>Sendeprotokoll</h3>
    {% if jobs %}
    <table>
      <thead>
        <tr>
          <th class="nowrap">Zeit</th>
          <th class="nowrap">Empfänger</th>
          <th class="nowrap">Status</th>
          <th>Details</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {% for job in jobs %}
        <tr>
          <td class="nowrap">{{ job.time }}</td>
          <td class="nowrap">{{ job.number }}</td>
          <td class="nowrap">
            {% if job.status == 'SUCCESS' %}
              <span class="badge ok">Zugestellt</span>
            {% elif job.status == 'PENDING' %}
              <span class="badge wait">Wird gesendet...</span>
            {% else %}
              <span class="badge err">Fehlgeschlagen</span>
            {% endif %}
          </td>
          <td>
            {% if job.status == 'SUCCESS' %}
              {{ job.pages }} Seite(n)
            {% elif job.status == 'PENDING' %}
              In Warteschlange / Wählt...
            {% else %}
              {{ job.error or job.dial or 'Abbruch' }}
            {% endif %}
          </td>
          <td class="nowrap" style="text-align:right;">
            <form method="post" action="/delete/{{ job.id }}" style="margin:0;">
              <button type="submit" class="del-btn" title="Eintrag löschen">✕</button>
            </form>
          </td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
      <p style="color:#64748b; font-size:0.9rem;">Noch keine Faxe versendet.</p>
    {% endif %}
  </div>
</body>
</html>
"""

def check_registration():
    reg_file = f"{STATUS_DIR}/reg.txt"
    try:
        if os.path.exists(reg_file) and (time.time() - os.path.getmtime(reg_file)) < 60:
            with open(reg_file) as f:
                return "Registered" in f.read()
    except Exception:
        pass
    return False

@app.route("/delete/<job_id>", methods=["POST"])
def delete_job(job_id):
    if job_id.isdigit():
        for path in [f"{STATUS_DIR}/{job_id}.json", f"{FAX_DIR}/fax_{job_id}.tiff"]:
            if os.path.exists(path):
                os.remove(path)
    return redirect(url_for("index"))

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        raw_num = request.form.get("number", "")
        number = re.sub(r"[^0-9+]", "", raw_num).replace("+", "00")
        pdf = request.files.get("pdf")

        if number and pdf:
            job_id = str(int(time.time()))
            pdf_path = f"/tmp/fax_{job_id}.pdf"
            tiff_path = f"{FAX_DIR}/fax_{job_id}.tiff"
            call_tmp = f"/spool/outgoing/.call_{job_id}.tmp"
            call_final = f"/spool/outgoing/call_{job_id}.call"
            status_file = f"{STATUS_DIR}/{job_id}.json"

            pdf.save(pdf_path)

            subprocess.run([
                "gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=tiffg3",
                "-sPAPERSIZE=a4", "-g1728x2292",  "-r204x196", "-dPDFFitPage",  f"-sOutputFile={tiff_path}", pdf_path
            ], check=True)

            with open(status_file, "w") as sf:
                json.dump({
                    "id": job_id,
                    "number": number,
                    "status": "PENDING",
                    "time": time.strftime("%d.%m.%Y %H:%M:%S")
                }, sf)

            with open(call_tmp, "w") as f:
                f.write(f"Channel: PJSIP/{number}@fritzbox_endpoint\n")
                f.write("Context: fax-out\n")
                f.write("Extension: s\n")
                f.write("Priority: 1\n")
                f.write(f"Setvar: FAXFILE=/var/spool/asterisk/fax/fax_{job_id}.tiff\n")
                f.write(f"Setvar: JOB_ID={job_id}\n")
                f.write(f"Setvar: TARGET_NUM={number}\n")

            os.rename(call_tmp, call_final)
            os.remove(pdf_path)
            return redirect(url_for("index"))

    jobs = []
    for filepath in sorted(glob.glob(f"{STATUS_DIR}/*.json"), reverse=True)[:15]:
        try:
            with open(filepath) as f:
                jobs.append(json.load(f))
        except Exception:
            pass

    has_pending = any(j.get("status") == "PENDING" for j in jobs)
    return render_template_string(HTML, jobs=jobs, has_pending=has_pending, is_registered=check_registration())

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
