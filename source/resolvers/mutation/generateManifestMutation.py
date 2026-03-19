import graphene
import shutil
from pathlib import Path

from schemas.graphql.manifestSchema import (
    ManifestValidationInput,
    ManifestGenerationResponse
)

from services.generateK8ResourcesService import (
    GenerateManifestService
)

class GenerateManifestMutation(graphene.Mutation):

    class Arguments:
        input = ManifestValidationInput(required=True)

    Output = ManifestGenerationResponse

    async def mutate(root, info, input):
        file_path = Path("/app/k8s_manifests")
        if file_path.exists():
            shutil.rmtree(file_path)

        result = await GenerateManifestService.execute(input)
        return ManifestGenerationResponse(**result)



'''
mutation GenerateManifest {
    generateManifest(
        input: {
            manifest: <manifest>
            format: "JSON"
            k8sVersion: "1.30"
            replacePlaceholders: false
        }
    ) {
        isValid
        warnings
        analysis
        recommendations
        kubernetesVersion
        generatedFiles
        generationMethod
        k8sValidation
        kubernetesManifests
        validationErrors
        crdGenerated
    }
}
'''
