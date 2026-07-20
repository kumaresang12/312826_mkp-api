import graphene
import boto3
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from schemas.graphql.emailNotificationSchema import EmailNotificationSchema
from config import config

class EmailNotificationMutation(graphene.Mutation):
    class Arguments:
        requested_by = graphene.String(required=True)
        provider_email = graphene.String(required=True)
        subject = graphene.String(required=True)
        html_content = graphene.String(required=True)

    Output = EmailNotificationSchema

    def mutate(self, info, **kwargs):
        requested_by = kwargs.get('requested_by')
        provider_email = kwargs.get('provider_email')
        subject = kwargs.get('subject')
        html_content = kwargs.get('html_content')
        html_content = html_content.replace("\n", "<br>").replace("\\n", "<br>")  # Replace newlines with <br> for HTML formatting
        marketplace_email = "marketplace@raimkp.com"

        # ses client initialization
        ses_client = boto3.client("sesv2", region_name="ca-central-1", aws_access_key_id=config.AWS_ACCESS_KEY_ID, aws_secret_access_key=config.AWS_SECRET_ACCESS_KEY)

        destination_addresses = {}
        msg = MIMEMultipart('mixed')
        msg['From'] = marketplace_email
        msg['To'] = provider_email
        msg['Subject'] = subject
        msg['Cc'] = ", ".join([requested_by, "riai-marketplace@accenture.com"])
        destination_addresses['ToAddresses'] = [provider_email]
        destination_addresses['CcAddresses'] = [requested_by, "riai-marketplace@accenture.com"]
        msg_body = MIMEMultipart('alternative')
        CHARSET = "utf-8"
        htmlpart = MIMEText(html_content.encode(CHARSET), 'html', CHARSET)
        msg_body.attach(htmlpart)
        msg.attach(msg_body)

        try:
            print(f"Sending email notification to {provider_email}")
            ses_client.send_email(
                FromEmailAddress=marketplace_email,
                Destination={
                    "ToAddresses": [provider_email]
                },
                Content={
                    'Raw':{
                        'Data': msg.as_string(),
                    }
                }
            )
        except Exception as e:
            print(f"Failed to send email notification: {e}")
            return EmailNotificationSchema(
                status_code=500,
                status_message=f"Failed to send email notification to {provider_email}: {e}"
            )


        return EmailNotificationSchema(
            status_code=200,
            status_message=f"Email notification sent to {provider_email}"
        )



'''
mutation {
    emailNotification (
        requestedBy: "<asset requester email>", 
        providerEmail:"<asset owner email>", 
        subject: "Email Notification"
        htmlContent: "<html content>"
    ) {
        statusCode
        statusMessage
    }
}'''