import os
from cloudfront_signed_cookies.signer import Signer
from datetime import datetime, timedelta
from config.config import CLOUDFRONT_KEY_ID, CLOUDFRONT_PRIV_KEY_PATH, CLOUDFRONT_DNS, CLOUDFRONT_COOKIE_EXPIRE_TIME


def generate_cnd_cookies():
    signer = Signer(
        cloudfront_key_id=CLOUDFRONT_KEY_ID,
        priv_key_file=CLOUDFRONT_PRIV_KEY_PATH
    )

    resource_path = f"https://{CLOUDFRONT_DNS}/*"
    expire_time = datetime.now() + timedelta(hours=int(CLOUDFRONT_COOKIE_EXPIRE_TIME))
    epoch_time = int(expire_time.timestamp())

    cookies = signer.generate_cookies(
        Policy={
            "Statement": [{
                "Resource": resource_path,
                "Condition": {"DateLessThan": {"AWS:EpochTime": epoch_time}}
            }]
        }
    )

    return cookies
