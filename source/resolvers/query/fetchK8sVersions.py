from schemas.graphql.k8sVersionSchema import K8sVersionOutputSchema, K8sVersionType
from services.k8sVersionService import KubernetesVersionDetector


async def fetch_k8s_versions(root, info):
    try:
 
        return K8sVersionOutputSchema(
            status_code=200,
            status_message="Success",
            data=K8sVersionType(
                supported_versions=list(KubernetesVersionDetector.VERSION_FEATURES.keys()),
                latest="1.30",
                features_by_version=KubernetesVersionDetector.VERSION_FEATURES,
                detected_version=KubernetesVersionDetector.detect_from_cluster()
            )
        )

    except Exception as e:
        print(f"ERROR while Fetching K8s Version Data: {str(e)}")
        return K8sVersionOutputSchema(
            status_code=500,
            status_message="Failed",
            data=None
        )
