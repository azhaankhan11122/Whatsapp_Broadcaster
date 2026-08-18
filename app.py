import streamlit as st
import pandas as pd
import tempfile
import os
import logging
from whatsapp_group_automation import WhatsAppConfig, ContactManager, WhatsAppInviter

# Configure a string buffer to capture logs for the UI
class StreamlitLogHandler(logging.Handler):
    def __init__(self, log_placeholder):
        super().__init__()
        self.log_placeholder = log_placeholder
        self.log_text = ""

    def emit(self, record):
        msg = self.format(record)
        self.log_text += f"{msg}\n"
        self.log_placeholder.text_area("Execution Logs", value=self.log_text, height=300)

st.set_page_config(page_title="WhatsApp Group Automation", page_icon="📱", layout="wide")

st.title("📱 WhatsApp Group Automation")
st.markdown("""
    Welcome to the WhatsApp Group Automation tool!
    This application allows you to automatically send group invitation links to a list of phone numbers
    using the **official Meta WhatsApp Business API**.

    *Note: The official API requires outbound messages to be sent using pre-approved Message Templates.*
""")

# Sidebar for configuration
st.sidebar.header("⚙️ Configuration")
st.sidebar.markdown("Enter your Meta WhatsApp Business API credentials.")

api_token = st.sidebar.text_input("API Token", type="password", help="Your Meta Graph API access token.")
phone_number_id = st.sidebar.text_input("Phone Number ID", help="The ID of the phone number sending the messages.")
template_name = st.sidebar.text_input("Template Name", value="group_invite_template", help="The exact name of your pre-approved message template in Meta Business Manager.")
template_lang = st.sidebar.text_input("Template Language", value="en_US", help="The language code for your template.")

st.header("1. Upload Contacts")
st.markdown("Upload a CSV or Excel file containing the phone numbers you want to invite.")
uploaded_file = st.file_uploader("Choose a CSV or Excel file", type=["csv", "xlsx", "xls"])
phone_column = st.text_input("Phone Number Column Name", value="phone_number", help="The name of the column containing the phone numbers in your file.")

if uploaded_file is not None:
    try:
        if uploaded_file.name.endswith('.csv'):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)

        st.success("File uploaded successfully!")
        st.dataframe(df.head(), use_container_width=True)

        if phone_column not in df.columns:
            st.error(f"Error: Column '{phone_column}' not found in the uploaded file.")
    except Exception as e:
        st.error(f"Error reading file: {e}")

st.header("2. Execution")
if st.button("🚀 Start Automation", type="primary"):
    if not api_token or not phone_number_id:
        st.error("Please provide both API Token and Phone Number ID in the sidebar.")
    elif not uploaded_file:
        st.error("Please upload a contacts file.")
    elif phone_column not in df.columns:
        st.error(f"Cannot proceed: Column '{phone_column}' is missing.")
    else:
        st.info("Starting automation process...")

        # Setup logging to Streamlit UI
        log_placeholder = st.empty()
        log_handler = StreamlitLogHandler(log_placeholder)
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        log_handler.setFormatter(formatter)

        # Get the logger from the main script and attach our handler
        wa_logger = logging.getLogger("whatsapp_group_automation")
        wa_logger.setLevel(logging.INFO)
        # Clear existing handlers to prevent duplicate logs if button is clicked multiple times
        wa_logger.handlers = []
        wa_logger.addHandler(log_handler)

        try:
            with st.spinner("Processing..."):
                # 1. Save uploaded file to a temporary file to use the existing ContactManager
                with tempfile.NamedTemporaryFile(delete=False, suffix=f".{uploaded_file.name.split('.')[-1]}") as tmp:
                    tmp.write(uploaded_file.getvalue())
                    tmp_path = tmp.name

                # 2. Parse Contacts
                wa_logger.info("Parsing uploaded file...")
                raw_numbers = ContactManager.parse_contacts_file(tmp_path, phone_column=phone_column)

                # Cleanup temp file
                os.unlink(tmp_path)

                if not raw_numbers:
                    st.error("No valid contacts found in the specified column.")
                else:
                    # 3. Validate and Format Numbers
                    valid_numbers = ContactManager.validate_and_format_numbers(raw_numbers)

                    st.metric("Total Valid Numbers", len(valid_numbers))

                    if not valid_numbers:
                        st.error("No valid phone numbers found after formatting.")
                    else:
                        # 4. Configure and Send
                        config = WhatsAppConfig(api_token=api_token, phone_number_id=phone_number_id)
                        inviter = WhatsAppInviter(config)

                        wa_logger.info("Starting message broadcast...")
                        results = inviter.send_invite_messages(valid_numbers, template_name, template_lang)

                        # Display Results
                        st.success("Workflow Complete!")
                        col1, col2 = st.columns(2)
                        with col1:
                            st.metric("✅ Successfully Sent", results['success'])
                        with col2:
                            st.metric("❌ Failed", results['failed'])

                        if results['failed'] > 0:
                            st.warning("Some messages failed to send. Check the logs above for specific error details from the Meta API.")

        except Exception as e:
            st.error(f"An unexpected error occurred: {e}")
            wa_logger.error(f"Exception: {e}")
