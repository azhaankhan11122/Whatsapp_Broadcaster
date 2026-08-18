# WhatsApp Group Automation

A Python-based automation workflow that parses phone numbers from a CSV or Excel file and uses the official Meta WhatsApp Business API to invite users to a group.

## Features

- **Robust Parsing & Validation:** Uses `pandas` and `phonenumbers` to read contacts from CSV/Excel and format them strictly to E.164 without the '+' sign (as required by the Meta API).
- **Modern Web UI:** Features a sleek, interactive UI powered by Streamlit for easy file uploads, configuration, and monitoring.
- **Secure Credential Management:** Supports `.env` files for secure CLI usage and masked input fields in the UI.
- **Graceful Error Handling:** Provides comprehensive logging and catches API errors effectively.

## Important Note on API Limitations

The **official Meta WhatsApp Business API (Cloud API) does not support programmatic group creation or directly adding participants to groups**.

This script implements the officially recommended workaround:
1. You manually create a group on your business number.
2. You generate a group invite link.
3. You create a **Message Template** in Meta Business Manager that includes this invite link.
4. This script reads your contacts and automatically sends that approved template message to everyone on your list.

*Note: You cannot send free-form text messages to initiate a conversation outside the 24-hour customer service window; you must use an approved template.*

## Installation

1. Clone the repository.
2. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

You can use this tool either via the modern web UI or the Command Line Interface.

### Option 1: Web UI (Recommended)

Run the Streamlit application:

```bash
streamlit run app.py
```

This will open a modern web interface in your browser where you can:
- Securely enter your API token and Phone Number ID.
- Upload your CSV or Excel contacts file.
- Specify your template name and language.
- View real-time logs and success/failure metrics.

### Option 2: CLI

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Fill in your actual credentials and template details in the `.env` file. (Do not commit this file).
3. Ensure you have a `contacts.csv` file in the directory.
4. Run the script:
   ```bash
   python3 whatsapp_group_automation.py
   ```
