# Play Integrity & Render Setup Guide

This document describes how to obtain your Google Service Account JSON file for the Play Integrity API and how to configure your Render environment variables.

## The "Chicken-and-Egg" Workflow (Avoid Uploading Twice)
You might wonder: *"The app needs the Render API URL, but Render needs the Play Console JSON file. Do I have to upload the app twice?"* 

No, you do not! Here is the chronological order to do it perfectly on the first try:

**Phase 1: Get the Render URL**
1. Push your Django backend code to Render.
2. Render will give you a domain immediately (e.g., `https://your-app-name.onrender.com`).
3. Set your Render Environment Variables for now with `DEBUG=True` (this completely disables Play Integrity checks temporarily). 
   - *You do not need the JSON file yet.*

**Phase 2: Build and Upload the Android App**
1. Open your Android Studio project.
2. Put your Render URL (`https://your-app-name.onrender.com`) into your Retrofit API Client.
3. Build your App Bundle (`.aab`).
4. Go to Google Play Console, create your App, and upload the `.aab` to **Internal Testing**. 

**Phase 3: Lock Down the Backend (Play Integrity)**
1. Now that your app is in the Play Console, you can follow **Step 1 to Step 4** below to link Google Cloud and download the **Service Account JSON**.
2. Finally, go back to Render, upload the JSON as a Secret File, and set `DEBUG=False`.
3. Your pipeline is now fully locked down securely!

---

## Step 1: Link your App to a Cloud Project
Play Integrity verification requires a Google Cloud project linked to your Google Play Console app.

1. Go to the [Google Play Console](https://play.google.com/console/) and select your Android application.
2. In the left-hand navigation menu, scroll down to **Release** and find **Setup** > **App integrity**.
3. Under the **Play Integrity API** section, click **Link Cloud project**.
4. Choose an existing Google Cloud project or create a new one.

## Step 2: Create a Service Account
Once the Cloud project is linked, you need to create a service account to generate the credentials JSON.

1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. At the top left, ensure you have selected the EXACT Google Cloud Project that you linked to your Play Console app in the previous step.
3. In the search bar at the top, search for **Service Accounts** and select it (under IAM & Admin).
4. Click **+ CREATE SERVICE ACCOUNT** at the top.
5. Provide a Service account name (e.g., `play-integrity-checker`) and click **Create and Continue**.
6. At the "Grant this service account access to project" step, you can assign it the role **Service Account User** or leave it blank (the Play Console permission we add later is what matters).
7. Click **Done**.

## Step 3: Generate and Download the JSON File
1. You will be redirected back to the Service Accounts list. Click on the email address of the service account you just created.
2. Go to the **KEYS** tab.
3. Click the **ADD KEY** dropdown and select **Create new key**.
4. Choose **JSON** as the key type.
5. Click **Create**.
   - **Important:** A `.json` file will be downloaded to your computer. Keep this file! This is your `GOOGLE_SERVICE_ACCOUNT_JSON` file.

## Step 4: Grant Permissions in Play Console
You need to explicitly tell the Play Console that your new service account is allowed to check integrity tokens.

1. Go back to the [Google Play Console](https://play.google.com/console/) -> **API access** list (under Setup).
2. Scroll to the "Service accounts" section.
3. Find your newly created service account. (If it's not there, click the refresh button).
4. Click **Grant access** next to the service account.
5. Under "App permissions", ensure your application is selected.
6. Check the boxes that give read access (specifically, **View app information (read-only)** and **Releases**). These are sufficient for checking Play Integrity.
7. Click **Invite user** or **Save**.

---

## Step 5: How to Configure Render

Render handles secret JSON files differently than small text strings. 

### Part A: Add the JSON as a Secret File
1. Go to your Web Service in Render.
2. Click on the **Environment** tab on the left.
3. Scroll down to **Secret Files**.
4. Click **Add Secret File**.
5. Set the **Filename** to `google-credentials.json`.
6. Set the **Contents** by opening the `.json` file you downloaded in Step 3 in a simple text editor (like Notepad or TextEdit), copying EXACTLY everything inside of it, and pasting it into the Render box.
7. Save the Secret File. Render stores this securely on your server directory at `/etc/secrets/google-credentials.json`.

### Part B: Set Environment Variables
In the same **Environment** tab, scroll to **Environment Variables** and add the following keys and values:

| Key | Value |
| :--- | :--- |
| `DJANGO_SETTINGS_MODULE` | `proxy.settings` |
| `DEBUG` | `False` |
| `SECRET_KEY` | *(Create a random 50-character string)* |
| `ALLOWED_HOSTS` | `your-render-app-url.onrender.com` |
| `OPENROUTER_API_KEY` | `sk-or-v1-...` *(Your OpenRouter API Key)* |
| `ANDROID_PACKAGE_NAME` | `com.yourcompany.yourapp` *(Your exact app package name)* |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | `/etc/secrets/google-credentials.json` |

*Note: The path `/etc/secrets/google-credentials.json` tells Django where to find the Secret File you created in Part A.*

> **IMPORTANT DEVELOPER NOTE:** In your `core/services/integrity.py`, the production code block for validating the token via `google-auth` is currently commented out, and returning a `NotImplementedError`. When you are ready to enforce integrity on Render (with `DEBUG=False`), you must uncomment the production path in `integrity.py` and install `google-auth` required dependencies.
