# Google Drive Koppeling (Read-Only) — Samenvatting & Stappenplan

Dit document vat samen hoe de **read-only Google Drive-koppeling** voor de *Personal Agent* (`personal_agent/`) werkt, waarom we voor **Google Picker (Optie B)** kiezen, hoe privacy en GitHub-veiligheid geregeld zijn, en welke stappen we doorlopen om het werkend te krijgen.

---

## 1. Wat we aan het doen zijn (en waarom Optie B)

De Personal Agent kan persoonlijke documenten lokaal analyseren vanuit:
1. Een **lokale map** op je eigen pc (ook mogelijk met een gesynchroniseerde *Google Drive for Desktop*-map — dan heb je geen Google API nodig).
2. Een **Google Drive-map** (strikt *alleen-lezen*).

Voor Google Drive ondersteunt `personal_agent/` twee authenticatiemethoden:
- **Optie A — Handmatig Access Token (OAuth 2.0 Playground):** snel voor een eenmalige test, maar het token verloopt na ongeveer **1 uur**. Tijdens ontwikkelen is dat onhandig.
- **Optie B — Google Picker in de browser (onze keuze):** eenmalig instellen via Google Cloud Console. Daarna haalt de browser bij elke klik op **Pick Drive Folder** automatisch een nieuw read-only token op en opent direct de vertrouwde Google Drive-mappenkiezer. De code hiervoor zit al in `personal_agent/app/static/index.html`.

---

## 2. Wat is een Google Cloud "Project" en kost het geld?

- **Geen kosten en geen creditcard nodig:** De **Google Drive API** en **Google Picker API** zijn gratis en werken zonder betaalaccount (*Billing*). De banner voor de *Free Trial* (\$300 tegoed) in Google Cloud Console mag je negeren.
- **Los van je Google One-abonnement:** Je bestaande Google One / AI-abonnement (~€21/mnd) is je consumentenabonnement voor opslag en Gemini. Google Cloud Console is de ontwikkelaarsomgeving en staat daar los van.
- **Wat het Project wél is:** Zie een Google Cloud Project als een **naamplaatje en toegangspasje** voor jouw lokale app (`ALS-Personal-Agent`). Google wil namelijk weten:
  1. **Welke API's** de app mag gebruiken (alleen *Google Drive API* en *Google Picker API*).
  2. **Wie de app is** (getoond op het Google-inlogscherm via *OAuth Consent Screen* & *Client ID*).
  3. **Waar de app vandaan mag komen** (alleen jouw lokale adres `http://127.0.0.1:8080`).
- **Waar blijven je bestanden?** Alles blijft gewoon in je eigen Google Drive staan; er wordt niets geüpload naar Google Cloud-servers.

---

## 3. Privacy, Read-Only Guardrails & Public GitHub Repository

Omdat deze GitHub-repository **public** is, gelden de volgende waarborgen:

1. **`.env` blijft strikt lokaal (nooit op GitHub):**
   - `personal_agent/.env` staat in `personal_agent/.gitignore` (net als `.env.local`, `token.json`, `credentials.json`, `client_secret*.json` en `data/*`).
   - Git negeert `personal_agent/.env` volledig bij `git add`, `git commit` en `git push`.
   - **Belangrijke regel:** Vul echte keys **uitsluitend** in `personal_agent/.env` in — **nooit** in `personal_agent/.env.example` (dat voorbeeldbestand staat wél in Git) en gebruik nooit `git add -f` op `.env`.
   - *Alternatief:* `personal_agent/private_data/drive_client.py` leest systeem-omgevingsvariabelen (`os.environ`) zelfs vóór `.env`, dus je kunt de waarden eventueel ook buiten de repo in je OS/shell zetten.
2. **Geen access tokens of client secrets in `.env` bij Optie B:**
   - In `personal_agent/.env` staan bij Optie B alleen de publieke browser-identifiers (`GOOGLE_DRIVE_API_KEY`, `GOOGLE_DRIVE_CLIENT_ID` en optioneel `GOOGLE_DRIVE_APP_ID`).
   - Het eigenlijke OAuth access token wordt pas na inloggen in de browser aangemaakt en blijft alleen tijdelijk in het geheugen van je browser.
3. **Hard afgedwongen Read-Only toegang:**
   - De backend (`personal_agent/private_data/drive_client.py`) accepteert uitsluitend scope `https://www.googleapis.com/auth/drive.readonly`. Schrijfscopes (`drive`, `drive.file`, etc.) worden geblokkeerd.
   - Alleen HTTP `GET`-verzoeken naar `/drive/v3/files` (lijst, download en export van Google Docs/Sheets/Slides) zijn toegestaan.

---

## 4. Stappenplan — Eenmalige Setup in Google Cloud Console

> `personal_agent/.env` is al lokaal aangemaakt vanuit `personal_agent/.env.example` (en staat in `.gitignore`).

1. **Project aanmaken**
   - Ga naar <https://console.cloud.google.com/> (negeer de *Free Trial / Billing*-banner).
   - Klik linksboven op **Select a project** → **New Project** (bijv. `ALS-Personal-Agent`) → **Create**.
   - Noteer optioneel het **Project Number** vanaf het dashboard (voor `GOOGLE_DRIVE_APP_ID`).
2. **Twee API's inschakelen**
   - Menu **☰ → APIs & Services → Library**:
     - Zoek **Google Drive API** → **Enable**.
     - Zoek **Google Picker API** → **Enable**.
3. **OAuth Consent Screen (Google Auth Platform) instellen**
   - Ga naar **Google Auth Platform** (of *APIs & Services → OAuth consent screen*).
   - Kies **External** en laat de app in **Testing**-modus staan (publiceren is niet nodig).
   - Voeg onder **Test users** je eigen Google-e-mailadres toe.
4. **OAuth Client ID aanmaken**
   - Ga naar **Clients → Create Client** (of *Credentials → Create Credentials → OAuth client ID*).
   - Application type: **Web application**.
   - **Authorized JavaScript origins:** voeg toe `http://127.0.0.1:8080`.
   - Kopieer de **Client ID** (eindigt op `.apps.googleusercontent.com`).
5. **API Key aanmaken & beperken**
   - Ga naar **Credentials → Create Credentials → API key**.
   - Klik op de key om restricties in te stellen:
     - **Website restrictions:** `http://127.0.0.1:8080/*`
     - **API restrictions:** alleen **Google Drive API** en **Google Picker API**.
   - Kopieer de **API key**.
6. **Lokaal invullen in `personal_agent/.env`**
   ```dotenv
   GOOGLE_DRIVE_API_KEY=<jouw_api_key>
   GOOGLE_DRIVE_CLIENT_ID=<jouw_client_id>.apps.googleusercontent.com
   GOOGLE_DRIVE_APP_ID=<optioneel_project_number>
   ```
   *(Laat `GOOGLE_DRIVE_ACCESS_TOKEN=` gewoon leeg.)*
7. **Starten en testen**
   - Start de lokale server: `python3 personal_agent/app/server.py` (of op Windows `personal_agent\run_personal_agent.bat`).
   - Open `http://127.0.0.1:8080` → tabblad **2. Investigate Private Files / Folder** → klik op **Pick Drive Folder**.

---

## 5. Gebruik door familie (broer) & toekomstige publieke uitrol

### Kleine groep (jij, je broer en bekenden — tot 100 gebruikers)
- Blijf in **Testing**-modus in Google Cloud Console.
- Voeg het Google-e-mailadres van je broer (of anderen, max. 100) toe onder **Test users**.
- **Gescheiden privacy:** Iedereen logt in met zijn *eigen* Google-account en ziet uitsluitend zijn *eigen* Google Drive — nooit bestanden van jou.
- Bij het inloggen toont Google in Testing-modus eenmalig *"Google hasn't verified this app"* → klik op **Advanced → Continue**.

### Later voor een brede publieke groep pALS
- Als onbekende gebruikers zonder test-lijst moeten kunnen inloggen, moet de app van **Testing** naar **In Production** met Google OAuth Verification.
- **Belangrijk aandachtspunt voor later:** `drive.readonly` is bij Google een *Restricted Scope*, waarvoor bij een publieke app een betaalde beveiligingsaudit (CASA) vereist is.
- **Slim alternatief voor een publieke versie:** Overstappen op de lichtere scope `drive.file` in combinatie met **Google Picker** (dan mag de app alleen bestanden/mappen lezen die de gebruiker zelf in de Picker kiest), waarvoor die zware audit niet nodig is.
