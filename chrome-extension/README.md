# Discount Hunter Cookie Sync (Chrome Extension)

Automatically keeps your **Render** deployment's cookies fresh for **BigBasket**, **Zepto**, **Blinkit**, **Swiggy Instamart**, **Amazon**, and **Flipkart Minutes** without copying from DevTools or redeploying Render.

## Setup (One Time)

1. Open your Discount Hunter dashboard on Render and go to **Settings → Platforms**.
2. Copy the **Sync Endpoint URL** (`https://<your-app>.onrender.com/api/sessions/sync`) and your **Sync Token**.
3. Open `chrome://extensions` in Chrome, enable **Developer mode** (top right), click **Load unpacked**, and select this `chrome-extension/` folder.
4. Click the extension icon, paste the **Sync Endpoint URL** and **Sync Token**, click **Save Config**, then click **Sync All Now**.

From then on, any time you browse or re-login to any of those 6 sites in Chrome, the extension automatically pushes updated cookies to MongoDB via your Render API (plus runs a background sync every 30 minutes).
