import os
import sys
import logging
import pandas as pd
import requests
import phonenumbers
from phonenumbers import NumberParseException
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class WhatsAppConfig:
    """Class to securely manage and validate API credentials."""
    def __init__(self, api_token=None, phone_number_id=None, business_account_id=None, api_version=None):
        # Load from .env only if arguments are not provided (e.g., CLI usage)
        if not any([api_token, phone_number_id]):
            load_dotenv()

        self.api_token = api_token or os.getenv("WHATSAPP_API_TOKEN")
        self.phone_number_id = phone_number_id or os.getenv("WHATSAPP_PHONE_NUMBER_ID")
        self.business_account_id = business_account_id or os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID")
        self.api_version = api_version or os.getenv("WHATSAPP_API_VERSION", "v18.0")

        self._validate_config()

    def _validate_config(self):
        missing_vars = []
        if not self.api_token or self.api_token == "your_access_token_here":
            missing_vars.append("WHATSAPP_API_TOKEN")
        if not self.phone_number_id or self.phone_number_id == "your_phone_number_id_here":
            missing_vars.append("WHATSAPP_PHONE_NUMBER_ID")
        # Note: Business Account ID might not be strictly necessary for just creating groups from a phone number,
        # but it's good to have for other WABA operations.

        if missing_vars:
            logger.warning(f"Missing or invalid configuration variables: {', '.join(missing_vars)}")
            logger.warning("Please ensure you have set them correctly in your environment or .env file.")

class ContactManager:
    """Class to handle reading contacts and validating phone numbers."""

    @staticmethod
    def parse_contacts_file(filepath, phone_column="phone_number"):
        """
        Parses a CSV or Excel file to extract phone numbers.

        Args:
            filepath (str): Path to the CSV or Excel file.
            phone_column (str): The name of the column containing phone numbers.

        Returns:
            list: A list of raw phone numbers extracted from the file.
        """
        logger.info(f"Parsing contacts file: {filepath}")
        try:
            if filepath.endswith('.csv'):
                df = pd.read_csv(filepath)
            elif filepath.endswith(('.xls', '.xlsx')):
                df = pd.read_excel(filepath)
            else:
                logger.error("Unsupported file format. Please provide a .csv or .xlsx file.")
                return []

            if phone_column not in df.columns:
                logger.error(f"Column '{phone_column}' not found in the file.")
                return []

            # Drop NA values and convert to string
            raw_numbers = df[phone_column].dropna().astype(str).tolist()
            logger.info(f"Successfully extracted {len(raw_numbers)} raw phone numbers.")
            return raw_numbers

        except FileNotFoundError:
            logger.error(f"File not found: {filepath}")
            return []
        except Exception as e:
            logger.error(f"Error parsing file: {str(e)}")
            return []

    @staticmethod
    def validate_and_format_numbers(raw_numbers, default_region="US"):
        """
        Validates phone numbers using the phonenumbers library and formats them to E.164.

        Args:
            raw_numbers (list): List of raw phone number strings.
            default_region (str): Default region code for parsing numbers without country codes (e.g., "US").

        Returns:
            list: A list of valid phone numbers formatted in E.164 (without the '+' sign as required by WA API).
        """
        valid_numbers = []
        invalid_numbers = []

        for raw_num in raw_numbers:
            try:
                # Ensure the number has a '+' if it looks like an international number but lacks it
                # Often CSVs strip leading '+' signs.
                num_to_parse = raw_num.strip()
                if not num_to_parse.startswith('+') and len(num_to_parse) > 10:
                    # Let's try parsing it as if it has a plus sign first
                    try_plus = '+' + num_to_parse
                    try:
                        parsed_num = phonenumbers.parse(try_plus, None)
                        if phonenumbers.is_valid_number(parsed_num):
                            num_to_parse = try_plus
                    except NumberParseException:
                        pass

                parsed_num = phonenumbers.parse(num_to_parse, default_region)

                if phonenumbers.is_valid_number(parsed_num):
                    # Format to E.164 (e.g., +14155552671)
                    e164_format = phonenumbers.format_number(parsed_num, phonenumbers.PhoneNumberFormat.E164)
                    # WhatsApp API typically expects numbers without the '+' sign
                    wa_format = e164_format.replace('+', '')
                    valid_numbers.append(wa_format)
                else:
                    invalid_numbers.append(raw_num)
            except NumberParseException as e:
                logger.debug(f"Could not parse number '{raw_num}': {str(e)}")
                invalid_numbers.append(raw_num)

        logger.info(f"Validation complete: {len(valid_numbers)} valid, {len(invalid_numbers)} invalid.")
        if invalid_numbers:
            logger.warning(f"Invalid numbers skipped: {', '.join(invalid_numbers)}")

        return valid_numbers


class WhatsAppInviter:
    """Class to handle sending WhatsApp Business API messages for group invitations."""

    def __init__(self, config):
        self.config = config
        self.base_url = f"https://graph.facebook.com/{self.config.api_version}/{self.config.phone_number_id}/messages"
        self.headers = {
            "Authorization": f"Bearer {self.config.api_token}",
            "Content-Type": "application/json"
        }

    def send_invite_messages(self, phone_numbers, template_name, language_code="en_US"):
        """
        Sends an invitation message to a list of phone numbers using a pre-approved message template.

        NOTE: The official Meta WhatsApp Business API does not support programmatic group creation
        or adding participants directly. The recommended workaround is to send individual messages.
        Furthermore, initiating conversations (business-initiated messages) requires the use of
        pre-approved Message Templates. You cannot send free-form text.

        The template should be configured in your Meta Business Manager to include the invite link.

        Args:
            phone_numbers (list): List of phone numbers to invite.
            template_name (str): The name of the pre-approved WhatsApp message template.
            language_code (str): The language code of the template (default: "en_US").

        Returns:
            dict: Summary of successful and failed message sends.
        """
        if not phone_numbers:
            logger.warning("No phone numbers provided to invite.")
            return {"success": 0, "failed": 0}

        logger.info(f"Attempting to send invites to {len(phone_numbers)} participants using template '{template_name}'.")

        success_count = 0
        failed_count = 0

        for phone_number in phone_numbers:
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": phone_number,
                "type": "template",
                "template": {
                    "name": template_name,
                    "language": {
                        "code": language_code
                    }
                    # If your template has variables (e.g., {{1}} for name),
                    # you would add a "components" list here.
                }
            }

            try:
                response = requests.post(self.base_url, json=payload, headers=self.headers)
                response.raise_for_status()
                logger.debug(f"Successfully sent invite to {phone_number}.")
                success_count += 1

            except requests.exceptions.HTTPError as e:
                logger.error(f"HTTP Error sending invite to {phone_number}: {e}")
                try:
                    logger.error(f"Response content: {e.response.json()}")
                except ValueError:
                    logger.error(f"Response content: {e.response.text}")
                failed_count += 1
            except requests.exceptions.RequestException as e:
                logger.error(f"Request Error sending invite to {phone_number}: {e}")
                failed_count += 1
            except Exception as e:
                logger.error(f"Unexpected Error sending invite to {phone_number}: {e}")
                failed_count += 1

        return {"success": success_count, "failed": failed_count}


def main():
    logger.info("Initializing WhatsApp Group Automation Workflow...")

    # Initialize configuration
    config = WhatsAppConfig()

    if not config.api_token or config.api_token == "your_access_token_here":
        logger.error("Failed to load valid API credentials. Exiting.")
        return

    logger.info("Credentials loaded successfully (validation passed).")

    # 1. Parse Contacts
    contacts_file = "contacts.csv"  # Ensure this file exists
    raw_numbers = ContactManager.parse_contacts_file(contacts_file, phone_column="phone_number")

    if not raw_numbers:
        logger.error("No valid contacts found. Exiting.")
        return

    # 2. Validate and Format Numbers
    valid_numbers = ContactManager.validate_and_format_numbers(raw_numbers)

    if not valid_numbers:
        logger.error("No valid phone numbers after formatting. Exiting.")
        return

    # 3. Send Group Invites
    # Note: As of current Meta API capabilities, automated group creation and management
    # are not directly supported. We simulate the workflow by sending an invite link via a Message Template.
    inviter = WhatsAppInviter(config)

    # In a real scenario, you must manually create a group on your business number,
    # generate an invite link, and create a Message Template in Meta Business Manager
    # that includes this link. Once approved, use that template name here.
    template_name = os.getenv("WHATSAPP_INVITE_TEMPLATE_NAME", "group_invite_template")
    template_language = os.getenv("WHATSAPP_INVITE_TEMPLATE_LANGUAGE", "en_US")

    results = inviter.send_invite_messages(valid_numbers, template_name, template_language)
    logger.info(f"Workflow Complete. Results: {results}")

if __name__ == "__main__":
    main()
