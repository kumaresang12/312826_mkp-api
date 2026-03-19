import json
from graphene import String, List, Mutation
from schemas.graphql.checkoutSchema import CheckoutOutputSchema
from config.config import KAFKA_TOPIC_FOR_CHECKOUT

def delivery_report(err, msg):
    """Called by Kafka in the background once a message is successfully delivered (or fails)."""
    if err is not None:
        print(f"Message delivery failed: {err}", flush=True)
    else:
        print(f"Message delivered to topic '{msg.topic()}' [Partition {msg.partition()}]", flush=True)

class CheckoutMutation(Mutation):
    class Arguments:
        order_id = String(required=True)
        name = String(required=True)
        assets = List(String, required=True)
    
    Output = CheckoutOutputSchema
    
    def mutate(self,info, **kwargs):
        order_id = kwargs.get("order_id")
        try:
            kafka_producer = info.context.get("kafka_producer")
            if not kafka_producer:
                raise Exception("Kafka producer not initialized")
            if not KAFKA_TOPIC_FOR_CHECKOUT:
                raise Exception("Kafka checkout topic not configured (KAFKA_CHECKOUT_TOPIC)")

            checkout_event = {
                "order_id": order_id,
                "name": kwargs["name"],
                "assets": kwargs["assets"],
            }
            checkout_event_json = json.dumps(checkout_event)

            kafka_producer.produce(
                topic=KAFKA_TOPIC_FOR_CHECKOUT,
                value=checkout_event_json.encode("utf-8"),
                key=str(order_id).encode("utf-8"),
                callback=delivery_report
            )

            return CheckoutOutputSchema(
                status_code = 200,
                status_message = f"Order checkout event for orderId: {order_id} queued for Kafka."
            )

        except Exception as e:
            print(f"exception occured while checkingout Order: {order_id} \n Exception {e}", flush=True)
            return CheckoutOutputSchema(
                status_code = 500,
                status_message = "Something went wrong while checkingout your order"
            )


