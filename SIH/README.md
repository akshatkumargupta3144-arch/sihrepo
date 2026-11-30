# Kharid Saathi (खरीद साथी) 🌾
### Farmer Procurement Slot Booking & Real-Time Queue Management System
**Smart India Hackathon 2026 | Problem Statement 26032**  
**Ministry / Department:** Ministry of Consumer Affairs, Food & Public Distribution — Department of Consumer Affairs (DoCA)  
**Theme:** Smart Automation | Software

---

## 🎯 Problem Statement 26032 & Our Solution

| Problem Statement Requirement | Kharid Saathi Implementation |
|---|---|
| **Farmer Registration & Slot Booking** | Farmers register with Land Record ID (`PB/LDH/2026/4207`) and book procurement slots by crop, trolley quantity, and nearest mandi. Stored in SQLite `farmers` and `tokens`. |
| **Real-time Queue Management** | Mandi weighbridge queue tracks physical arrivals, yard queues, and tokens being weighed live. Farmers receive dynamic "Leave Home At" updates so they don't wait in lines. |
| **SMS / App Notifications** | Every registration, slot booking, rate change, call-next action, or weighbridge delay writes to `sms_logs` table and displays on the SMS notification panel. Keypad phone compatible! |
| **Procurement & Payment Status Tracking** | Step-by-step audit trail (Gate Entry -> Weighing & Moisture Analysis -> J-Form Generation -> Bank Credit) with countdown to the statutory **72-hour direct bank transfer deadline**. |
| **Reduced Mandi Congestion** | Multi-centre live waiting comparison allows farmers to choose less congested mandis and balance arrivals. |

---

## 🏗️ Architecture & Technology Stack

- **Backend**: Python 3 with **Flask** (REST APIs).
- **Database**: **SQLite3** (`kharid_saathi.db`) — lightweight, zero external setup, persistent across restarts.
- **Frontend**: Responsive, high-contrast web app with **Bilingual (English & Hindi)** toggle and real-time live polling every 5 seconds.
- **Officer Gate**: Protected Mandi Officer portal (ID: `PYL2026` / Password: `mandi123`) to call tokens, report issues, and update daily procurement rates.

---

## 🚀 How to Run the Prototype

1. **Option A (1-Click)**:
   Double-click `run.bat` in this folder.

2. **Option B (Command Line)**:
   ```powershell
   cd C:\Users\bikig\.gemini\antigravity\scratch\kharid-saathi
   py app.py
   ```
3. Open your browser at:
   👉 **http://127.0.0.1:5000**

---

## 📊 Database Schema (`kharid_saathi.db`)

1. **`farmers`**: Stores farmer profiles, land record numbers, acreage, bank account, and SMS language preferences.
2. **`centres`**: Procurement centres (Payal, Khanna, Doraha, Sahnewal) with capacity and live yard counts.
3. **`rates`**: Daily procurement MSP rates per crop (Wheat, Paddy, Maize, Cotton) per centre.
4. **`tokens`**: Procurement tokens (`T-42`, gate codes, status: `booked`, `atgate`, `weighing`, `done`, `noshow`, moisture %, quintals, J-Form ID, payment).
5. **`mandi_queue`**: Live weighbridge state (current token being weighed, processing rate/hr, weighbridge delay status).
6. **`sms_logs`**: Log of all automated SMS dispatches.

---

## 🎙️ Hackathon Judge Demo Walkthrough (3 Minutes)

1. **Start on Farmer Screen**:
   - Show **Step 1 (Register)**: Click "Register me" — show how the system saves to SQLite and triggers a confirmation SMS.
   - Show **Step 2 (Book a Slot)**: Pick crop (Wheat), adjust trolleys, pick a centre (Payal Centre). Explain the live yard wait time. Click "Confirm booking and get token".
   - Show **Step 3 (My Token)**: Token `T-42` with gate pass code `PB-PYL-4207` and dynamic "When to leave home" calculated departure time.
   - Show **Step 4 (Live Queue)**: Visual yard queue showing tokens ahead, now weighing, and switch centre option.
   - Show **Step 5 (Payment & J-Form)**: J-Form `JF/PB/2026/88421` and 72-hour statutory payment deadline progress.
2. **Switch to Mandi Officer Portal**:
   - Click **Mandi Officer** at top-right. Log in with Demo Credentials (`PYL2026` / `mandi123`).
   - Click **Queue Control** -> click **Call next token**.
   - Switch back to Farmer view or observe SMS panel: Token advanced from 40 to 41, and an SMS was logged in real time!
   - Click **Today's Rates** -> increase Wheat rate and click **Update Rates**. Return to Farmer booking screen to prove live rate card update.
3. **Show SQLite Database**:
   - Show judges `kharid_saathi.db` in the project folder to prove it's a real database, not just frontend mock data.
   - Click **Reset Demo Data** in the footer or side panel if you need to demonstrate the flow to another judge!
