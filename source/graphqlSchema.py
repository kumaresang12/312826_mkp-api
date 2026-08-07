import graphene
from graphene import UUID
from graphene.types.generic import GenericScalar
from graphene_file_upload.scalars import Upload


#Schema
from schemas.graphql.cartSchema import FetchCartOutput
from schemas.graphql.fetchAssetTypeSchema import AssetTypeOutputSchema
from schemas.graphql.fetchEcosystemPartnerSchema import EcosystemOutputSchema
from schemas.graphql.fetchIndustrySchema import IndustryOutputSchema
from schemas.graphql.fetchValidatorStatusSchema import FetchValidatorStatusOutputSchema
from schemas.graphql.fetchContributionCountSchema import FetchContributioCountOutputSchema
from schemas.graphql.fetchContributionByDepartmentSchema import FetchContributionByDepartmentOutputSchema
from schemas.graphql.fetchContributionsSchema import FetchContributionsOutputSchema
from schemas.graphql.authSchema import LoginDetailsType
from schemas.graphql.fetchCatalogSchema import CatalogOutputSchema
from schemas.graphql.validateSCMSchema import FetchToolsOutputSchema
from schemas.graphql.fetchSCMConfigSchema import fetchSCMConfigOutputSchema
from schemas.graphql.fetchDataHubContentSchema import StoredFileOutputSchema
from schemas.graphql.catalogSearchSchema import CatalogSearchResponse
from schemas.graphql.k8sVersionSchema import K8sVersionOutputSchema
from schemas.graphql.validateManifestSchema import ManifestAnalysisResponse
from schemas.graphql.checkRegistryImageExistsSchema import CheckImageExistsOutput

from schemas.graphql.objectStoreSchema import FetchObjectStoreOutputSchema
from schemas.graphql.catalogueSchemas import (
    FetchAgentsOutput,
    FetchMCPOutput,
    FetchMethodOutput,
    FetchProductOutput,
    FetchSkillOutput,
    FeaturedAssetsOutput,
    FetchDataProductsOutput,
    FetchPluginOutput, 
)
from schemas.graphql.fetchDomainSchema import DomainOutputSchema
from schemas.graphql.fetchDepartmentSchema import DepartmentOutputSchema
from schemas.graphql.createVectorDbConfigSchema import CreateVectorOutputSchema
from schemas.graphql.validateVectorConfigSchema import ValidationResponse
from schemas.graphql.updateCatalogSchema import AssetTypeMutationResponseType
from schemas.graphql.catalogReadSchema import CatalogQueryResponseType
from schemas.graphql.fetchVectorConfigSchema import fetchVectorConfigOutputSchema
from schemas.graphql.secretStoreSchema import FetchPrefixSecretsResponse
from schemas.graphql.fetchSolutionSchema import SolutionOutputSchema
from schemas.graphql.recommendAgentsSchema import RecommendAgentsOutputSchema
from schemas.graphql.validateAgentSchema import ValidateAgentOutput
from schemas.graphql.validateA2AAgentSchema import ValidateA2AAgentOutput
from schemas.graphql.fetchSectionsSchema import FetchCatalogOutput
from schemas.graphql.fetchFavoritesSchema import FetchUserAssetsOutput
from schemas.graphql.deleteVectorConfigSchema import DeleteVectorConfigOutputSchema
from schemas.graphql.editVectorConfigSchema import EditVectorConfigOutputSchema
from schemas.graphql.addCatalogSchema import AddCatalogResponseType
from schemas.graphql.addCatalogDataSchema import AddCatalogDataResponseType
from schemas.graphql.fetchCatalogDataSchema import FetchCatalogDataResponseType
from schemas.graphql.saveCatalogDataSchema import SaveCatalogDataResponseType
from schemas.graphql.fetchLeftNavCatalogDataSchema import FetchLeftNavCatalogResponseType
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema
from schemas.graphql.fetchChatHistorySchema import ChatHistoryOutputSchema
from schemas.graphql.fetchDisplayCardSchema import FetchDisplayCardResponseType
from schemas.graphql.updateDisplayCardSchema import UpdateDisplayCardItemsResponseType
from schemas.graphql.fetchDepartmentCatalogSchema import FetchDepartmentCatalogResponseType
from schemas.graphql.updateDepartmentCatalogSchema import UpdateDepartmentCatalogResponseType
from schemas.graphql.fetchMcpContributionsSchema import FetchMcpContributionsOutputSchema
from schemas.graphql.fetchSkillContributionsSchema import FetchSkillContributionsOutputSchema
from schemas.graphql.fetchPluginContributionsSchema import FetchPluginContributionsOutputSchema
from schemas.graphql.validateDeployedMcpContributionSchema import ValidateDeployedMcpContributionOutput
from schemas.graphql.registryConfigSchema import FetchRegistryConfigOutput
from schemas.graphql.validateMcpSchema import ValidateMcpOutput

from schemas.graphql.tenantTypeSchema import TenantType, TenantMutationResponseType
from schemas.graphql.tenantInputSchema import CreateTenantInput
from schemas.graphql.hierarchyNodeInputSchema import CreateNodeInput
from schemas.graphql.hierarchyNodeTypeSchema import HierarchyNodeCreateType, HierarchyNodeMutationResponseType, HierarchyNodeCreateMutationResponseType
from schemas.graphql.updateTenantInputSchema import UpdateTenantInput
from schemas.graphql.updateTenantTypeSchema import UpdateTenantResponseType
from schemas.graphql.updateNodeInputSchema import UpdateNodeInput
from schemas.graphql.updateNodeTypeSchema import UpdateNodeResponseType
from schemas.graphql.attachEntityInputSchema import AttachEntityInput
from schemas.graphql.attachedEntityTypeSchema import AttachedEntityType, AttachEntityResponseType
from schemas.graphql.detachEntityInputSchema import DetachEntityInput
from schemas.graphql.detachEntityTypeSchema import DetachEntityResponseType


from schemas.graphql.validateDataSkillsManifestSchema import ValidateDataSkillsManifestOutput
from schemas.graphql.saveDataProductContributionSchema import SaveDataProductContributionOutputSchema
from schemas.graphql.fetchDataProductContributionsSchema import FetchDataProductContributionsOutputSchema
from schemas.graphql.addDataProductManifestToObjectStoreSchema import AddDataProductManifestToObjectStoreOutputSchema
from schemas.graphql.updateDataProductContributionStatusSchema import UpdateDataProductContributionStatusOutputSchema
from schemas.graphql.activateDataProductContributionSchema import ActivateDataProductContributionResponseSchema
from schemas.graphql.fetchmanifestFromObjectStoreSchema import FetchManifestFromObjectStoreResponseType
from schemas.graphql.agentRunCountSchema import IncrementAgentRunCountResponseType, FetchAgentRunCountsResponseType


#Query
from resolvers.query.fetchCartQuery import fetch_cart_query
from resolvers.query.fetchAssetTypeQuery import fetch_asset_types
from resolvers.query.fetchEcosystemPartner import fetch_ecosystem_partner
from resolvers.query.fetchIndustry import fetch_industry
from resolvers.query.fetchValidatorStatus import fetch_validator_status
from resolvers.query.fetchContributionCount import fetch_contribution_counts
from resolvers.query.fetchContributionByDepartment import fetch_department_contribution_counts
from resolvers.query.fetchContributions import fetch_contributions
from resolvers.query.authQuery import (
    resolve_loginUrl,
    resolve_loginDetails,
)
from resolvers.query.adminAgentQuery import AdminAgentQuery
from resolvers.query.fetchCatalog import fetch_catalog
from resolvers.query.llmConfigQuery import LlmConfigQuery
from resolvers.query.projectQuery import ProjectQuery
from resolvers.query.validateGit import validateSCM
from resolvers.query.fetchSCMConfigQuery import fetch_scmConfig
from resolvers.query.fetchContentDataHub import fetch_stored_file
from resolvers.query.catalogSearchQuery import catalog_semantic_search
from resolvers.query.fetchK8sVersions import fetch_k8s_versions
from resolvers.query.validateManifest import validate_manifest
from resolvers.query.analyzeManifest import analyze_manifest
from resolvers.query.checkRegistryImageExists import check_image_exists
from resolvers.query.fetchObjectStoreDetails import fetch_object_store_data
from resolvers.query.fetchAgentsQuery import fetch_agents_query
from resolvers.query.fetchMCPsQuery import fetch_mcps_query
from resolvers.query.fetchMethodsQuery import fetch_methods_query
from resolvers.query.fetchProductsQuery import fetch_products_query
from resolvers.query.fetchSkillsQuery import fetch_skills_query
from resolvers.query.fetchDomainsQuery import fetch_domains
from resolvers.query.fetchDepartmentsQuery import fetch_departments
from resolvers.query.complianceCheckQuery import ComplianceCheckQuery
from resolvers.query.appConfigQuery import AppConfigQuery
from resolvers.query.readCatalogQuery import get_catalog_items_resolver
from resolvers.query.fetchVectorConfigQuery import fetch_vectorConfig
from resolvers.query.fetchSecretStoreDetails import fetchSecretStoreConfig
from resolvers.query.fetchSolution import fetch_solutions
from resolvers.query.featuredAgentQuery import featured_assets_query
from resolvers.query.recommendAgentsQuery import recommend_agents_query
from resolvers.query.validationQuery import ValidationQuery
from resolvers.query.validateAgentQuery import validate_agent
from resolvers.query.validateA2AAgentQuery import validate_a2a_agent
from resolvers.query.fetchFavoritesQuery import fetch_user_assets
from resolvers.query.fetchSectionsQuery import fetch_sections
from resolvers.query.fetchCatalogDataQuery import fetch_catalog_data_resolver
from resolvers.query.fetchLeftNavCatalogDataQuery import fetch_left_nav_catalog_data_resolver
from resolvers.query.navigationPaneQuery import NavigationPaneQuery
from resolvers.query.invokeAgentRuntime import runtime_invocation_handler
from resolvers.query.fetchChatHistoryQuery import fetch_chat_history
from resolvers.query.runtimeQuery import RuntimeQuery
from resolvers.query.fetchDisplayCardQuery import fetch_display_card_resolver
from resolvers.query.fetchDepartmentCatalogQuery import fetch_department_catalog_resolver
from resolvers.query.authAgentQuery import AuthAgentQuery
from resolvers.query.fetchMcpContributions import fetch_mcp_contributions
from resolvers.query.fetchSkillContributions import fetch_skill_contributions
from resolvers.query.validateMcpQuery import validate_mcp
from resolvers.query.tenantHierarchyQuery import TenantHierarchyQuery
from resolvers.query.fetchPluginContributions import fetch_plugin_contributions
from resolvers.query.validateMcpQuery import validate_mcp
from resolvers.query.fetchDataProductsQuery import fetch_data_products_query
from resolvers.query.validateDataSkillsManifestQuery import validate_dataskills_manifest
from resolvers.query.fetchDataProductContribution import fetch_data_product_contributions
from resolvers.query.fetchManifestFromObjectStore import fetch_manifest_from_object_store
from resolvers.query.fetchAgentRunCounts import fetch_agent_run_counts
from resolvers.query.fetchPluginsQuery import fetch_plugins_query

#Mutation
from resolvers.mutation.addCartMutation import AddCartMutation
from resolvers.mutation.removeCartMutation import RemoveCartMutation
from resolvers.mutation.adminAgentMutation import AdminAgentMutation
from resolvers.mutation.addCartMutation import AddCartMutation
from resolvers.mutation.removeCartMutation import RemoveCartMutation
from resolvers.mutation.saveContribution import SaveContributionMutation
from resolvers.mutation.saveSkillContribution import SaveSkillContributionMutation
from resolvers.mutation.savePluginContribution import SavePluginContributionMutation
from resolvers.mutation.reviewSkillContribution import ReviewSkillContributionMutation
from resolvers.mutation.reviewPluginContribution import ReviewPluginContributionMutation
from resolvers.mutation.approvePluginContribution import ApprovePluginContributionMutation
from resolvers.mutation.rejectPluginContribution import RejectPluginContributionMutation
from resolvers.mutation.needsChangesPluginContribution import NeedsChangesPluginContributionMutation
from resolvers.mutation.approveSkillContribution import ApproveSkillContributionMutation
from resolvers.mutation.rejectSkillContribution import RejectSkillContributionMutation
from resolvers.mutation.needsChangesSkillContribution import NeedsChangesSkillContributionMutation
from resolvers.mutation.validateContribution import ValidateContributionMutation
from resolvers.mutation.validateSkillContribution import ValidateSkillContributionMutation
from resolvers.mutation.validateDeployedSkillContribution import ValidateDeployedSkillContributionMutation
from resolvers.mutation.reviewContribution import ReviewContributionMutation
from resolvers.mutation.approveContribution import ApproveContributionMutation
from resolvers.mutation.rejectContribution import RejectContributionMutation
from resolvers.mutation.needsChangesContribution import NeedsChangesContributionMutation
from resolvers.mutation.imageGenContribution import ImageGenContributionMutation
from resolvers.mutation.deploySourceCodeContribution import DeploySourceCodeContributionMutation
from resolvers.mutation.saveCustomRuntimeContribution import SaveCustomRuntimeContributionMutation
from resolvers.mutation.activateAgentContribution import ActivateAgentContributionMutation
from resolvers.mutation.activateSkillContribution import ActivateSkillContributionMutation
from resolvers.mutation.activatePluginContribution import ActivatePluginContributionMutation
from resolvers.mutation.validatePluginContribution import ValidatePluginContributionMutation
from resolvers.mutation.llmconfigMutation import LlmConfigMutation
from resolvers.mutation.projectMutation import ProjectMutation
from resolvers.mutation.scmConfigMutation import SCMConfigMutation
from resolvers.mutation.generateManifestMutation import GenerateManifestMutation
from resolvers.mutation.uploadManifestMutation import UploadManifestMutation
from resolvers.mutation.updateProvisionStatus import update_provision_status
from resolvers.mutation.dbConnectionMutation import DBConnectionMutation
from resolvers.mutation.complianceCheckMutation import ComplianceCheckMutation
from resolvers.mutation.appConfigMutation import AppConfigMutation
from resolvers.mutation.createVectorDbConfigMutation import CreateVectorConfig
from resolvers.mutation.validateVectorConfigMutation import ValidateMilvus
from resolvers.mutation.updateCatalogMutation import UpdateAssetTypes
from resolvers.mutation.ObjectStorageValidationMutation import ObjectStorageValidation
from resolvers.mutation.ObjectStoreConfiguarationMutation import ObjectStoreConfiguration
from resolvers.mutation.secretStoreValidationMutation import SecretStoreValidation
from resolvers.mutation.saveSecretMutation import SaveSecret
from resolvers.mutation.checkoutMutation import CheckoutMutation
from resolvers.mutation.keycloakAdminMutation import KeycloakAdminMutation
from resolvers.mutation.KubernetesDeployment import KubernetesDeployment
from resolvers.mutation.agentMutation import  AgentMutation
from resolvers.mutation.createRepoForImageSubmission import CreateRepoForImageSubmissionMutation
from resolvers.mutation.favoriteAssetMutation import InsertFavoriteAssetMutation,RemoveFavoriteAssetMutation
from resolvers.mutation.validationMutation import ValidationMutation
from resolvers.mutation.editVectorConfigMutation import EditVectorConfig
from resolvers.mutation.deleteVectorConfigMutation import DeleteVectorConfig
from resolvers.mutation.addCatalogMutation import AddCatalog
from resolvers.mutation.addCatalogDataMutation import AddCatalogData
from resolvers.mutation.saveCatalogDataMutation import SaveCatalogData
from resolvers.mutation.navigationPaneMutation import NavigationPaneMutation
from resolvers.mutation.checkSessionIdMutation import CheckSessionIdMutation
from resolvers.mutation.runtimeMutation import RuntimeMutation
from resolvers.mutation.updateDisplayCardMutation import UpdateDisplayCardItems
from resolvers.mutation.updateDepartmentCatalogMutation import UpdateDepartmentCatalog
from resolvers.mutation.updateApproveStatusMutation import UpdateApproveStatusMutation
from resolvers.mutation.packageUpdateApproveStatusMutation import PackageUpdateApproveStatusMutation
from resolvers.mutation.packageDeploymentMutation import PackageDeployment
from resolvers.mutation.authAgentMutation import AuthAgentMutation
from resolvers.mutation.uploadCatalogPolicies import UploadCatalogPoliciesMutation
from resolvers.mutation.uploadMcpWiki import UploadMcpWikiMutation
from resolvers.mutation.uploadPluginWiki import UploadPluginWiki
from resolvers.mutation.saveMcpContribution import SaveMcpContribution
from resolvers.mutation.reviewMcpContribution import ReviewMcpContributionMutation
from resolvers.mutation.updateMcpStatusContribution import UpdateMcpStatusContribution
from resolvers.mutation.activateMcpContribution import ActivateMcpContribution
from resolvers.mutation.validateDeployedMcpContribution import ValidateDeployedMcpContributionMutation
from resolvers.mutation.packageUpdateDeployStatusMutation import PackageUpdateDeployStatusMutation
from resolvers.mutation.addManifestToObjectStoreMutation import AddManifestToObjectStore
from resolvers.mutation.approveDeployedAgentMutation import ApproveDeployedAgentMutation
from resolvers.mutation.containerRegistryMutation import (
    TestRegistryConnectivityMutation,
    TestImagePullMutation,
    TestImagePushMutation,
)
from resolvers.mutation.saveRegistryConfigMutation import (
    SaveRegistryConfigMutation,
    fetch_registry_config_resolver,
)
from resolvers.mutation.manifestLanguageTranslationMutation import ManifestLanguageTranslationMutation
from resolvers.mutation.repoDownloadMutation import CloneAndDownloadRepo
from resolvers.mutation.hierarchyNodeMutation import HierarchyNodeMutation
from resolvers.mutation.tenantMutation import TenantMutation
from resolvers.mutation.updateTenantMutation import UpdateTenantMutation
from resolvers.mutation.updateNodeMutation import UpdateNodeMutation
from resolvers.mutation.attachEntityMutation import AttachEntityMutation
from resolvers.mutation.detachEntityMutation import DetachEntityMutation
from resolvers.mutation.activateNodeMutation import ActivateNodeMutation

class Query(AdminAgentQuery,LlmConfigQuery,ProjectQuery,ComplianceCheckQuery,AppConfigQuery,ValidationQuery,NavigationPaneQuery,RuntimeQuery,AuthAgentQuery,TenantHierarchyQuery,graphene.ObjectType):
    fetchAssetTypes = graphene.Field(AssetTypeOutputSchema, resolver=fetch_asset_types)
=======
from resolvers.mutation.saveDataProductContribution import SaveDataProductContributionMutation
from resolvers.mutation.addDataProductManifestToObjectStore import AddDataProductManifestToObjectStore
from resolvers.mutation.updateDataProductContributionStatus import UpdateDataProductContributionStatusMutation
from resolvers.mutation.activateDataProductContribution import ActivateDataProductContributionMutation
from resolvers.mutation.repoDownloadMutation import CloneAndDownloadRepo
from resolvers.mutation.agentRunCountMutation import IncrementAgentRunCountMutation

class Query(AdminAgentQuery,LlmConfigQuery,ProjectQuery,ComplianceCheckQuery,AppConfigQuery,ValidationQuery,NavigationPaneQuery,RuntimeQuery,AuthAgentQuery,graphene.ObjectType):
    fetchAssetTypes = graphene.Field(AssetTypeOutputSchema, lang=graphene.String() ,resolver=fetch_asset_types)
    fetchSolutions = graphene.Field(SolutionOutputSchema, resolver=fetch_solutions)
    fetchEcosystemPartner = graphene.Field(EcosystemOutputSchema, resolver=fetch_ecosystem_partner)
    fetchIndustry = graphene.Field(IndustryOutputSchema, resolver=fetch_industry)
    fetchValidatorStatus = graphene.Field(FetchValidatorStatusOutputSchema, contribution_id=graphene.UUID(required=True),lang=graphene.String(), resolver=fetch_validator_status)
    fetchContributionCount = graphene.Field(FetchContributioCountOutputSchema, statuses=graphene.List(graphene.String), resolver=fetch_contribution_counts)
    fetchContributionByDepartment = graphene.Field(FetchContributionByDepartmentOutputSchema, lang=graphene.String(),  resolver=fetch_department_contribution_counts)
    fetchContributions = graphene.Field(FetchContributionsOutputSchema, agentName=graphene.String(), departments=graphene.List(graphene.String), statuses=graphene.List(graphene.String),lang=graphene.String(), failureTypes=graphene.List(graphene.String), resolver=fetch_contributions)
    fetchMcpContributions = graphene.Field(FetchMcpContributionsOutputSchema, mcpName=graphene.String(), departments=graphene.List(graphene.String), statuses=graphene.List(graphene.String),lang=graphene.String(), resolver=fetch_mcp_contributions)
    fetchContributionSkill = graphene.Field(FetchSkillContributionsOutputSchema, skillName=graphene.String(), departments=graphene.List(graphene.String), statuses=graphene.List(graphene.String), resolver=fetch_skill_contributions)
    fetchPluginContributions = graphene.Field(FetchPluginContributionsOutputSchema, pluginName=graphene.String(), departments=graphene.List(graphene.String), statuses=graphene.List(graphene.String), resolver=fetch_plugin_contributions)
    fetch_cart = graphene.Field(FetchCartOutput, name=graphene.String(required=True),status=graphene.String(required=True), resolver=fetch_cart_query)
    loginUrl = graphene.String(resolver=resolve_loginUrl)
    loginDetails = graphene.Field(LoginDetailsType, resolver=resolve_loginDetails)
    fetchcatalog = graphene.Field(CatalogOutputSchema, resolver=fetch_catalog)
    validateSCMConf = graphene.Field(FetchToolsOutputSchema, url=graphene.String(required=True),token=graphene.String(required=True),organization=graphene.String(required=True), scmType=graphene.String(required=True), enterpriseId=graphene.String(required=True), resolver=validateSCM)
    fetchscmconfig = graphene.Field(fetchSCMConfigOutputSchema,resolver=fetch_scmConfig)
    fetchDataHubFileContent = graphene.Field(StoredFileOutputSchema, file_path=graphene.String(required=True), file_name=graphene.String(required=True),lang=graphene.String(), resolver=fetch_stored_file)
    catalogSearch = graphene.Field(CatalogSearchResponse,query=graphene.String(required=True),resolver=catalog_semantic_search)
    fetchK8sVersions = graphene.Field(K8sVersionOutputSchema, resolver=fetch_k8s_versions)
    validateManifest = graphene.Field(ManifestAnalysisResponse, file = Upload(required=True) ,resolver=validate_manifest)
    analyzeManifest = graphene.Field(ManifestAnalysisResponse, file = Upload(required=True) ,resolver=analyze_manifest)
    checkImageExists = graphene.Field(CheckImageExistsOutput, project_path = graphene.String(required=True), resolver=check_image_exists)
    readCatalog = graphene.Field(CatalogQueryResponseType, resolver=get_catalog_items_resolver)
    listVectorConfig = graphene.Field(fetchVectorConfigOutputSchema, lang=graphene.String(),resolver=fetch_vectorConfig)
    fetchSecretStoreConfiguration = graphene.Field(FetchPrefixSecretsResponse, resolver=fetchSecretStoreConfig)
    fetchAgents = graphene.Field(FetchAgentsOutput, asset_id=graphene.String(), asset_ids=graphene.List(graphene.String), lang=graphene.String(), page=graphene.Int(), limit=graphene.Int(), catalog_id=graphene.Int(), catalog_data_id=graphene.Int(), audience=graphene.List(graphene.String), tenant_code=graphene.String(), resolver=fetch_agents_query)
    fetchMCPs = graphene.Field(FetchMCPOutput, asset_id=graphene.String(), asset_ids=graphene.List(graphene.String), lang=graphene.String(), page=graphene.Int(), limit=graphene.Int(), catalog_id=graphene.Int(), catalog_data_id=graphene.Int(), resolver=fetch_mcps_query)
    fetchPlugins = graphene.Field(FetchPluginOutput, asset_id=graphene.String(), asset_ids=graphene.List(graphene.String), lang=graphene.String(), page=graphene.Int(), limit=graphene.Int(), catalog_id=graphene.Int(), catalog_data_id=graphene.Int(), resolver=fetch_plugins_query)
    fetchMethods = graphene.Field(FetchMethodOutput, asset_id=graphene.String(), resolver=fetch_methods_query)
    fetchProducts = graphene.Field(FetchProductOutput, asset_id=graphene.String(), resolver=fetch_products_query)
    fetchSkills = graphene.Field(FetchSkillOutput, asset_id=graphene.String(), asset_ids=graphene.List(graphene.String), lang=graphene.String(), page=graphene.Int(), limit=graphene.Int(), catalog_id=graphene.Int(), catalog_data_id=graphene.Int(), audience=graphene.List(graphene.String), resolver=fetch_skills_query)
    fetchDomains = graphene.Field(DomainOutputSchema, lang=graphene.String(),resolver=fetch_domains)
    fetchDepartments = graphene.Field(DepartmentOutputSchema, lang=graphene.String(), resolver=fetch_departments)
    fetchObjectStoredata = graphene.Field(FetchObjectStoreOutputSchema, resolver=fetch_object_store_data)
    featuredAgents = graphene.Field(FeaturedAssetsOutput,resolver=featured_assets_query)
    recommendAgents = graphene.Field(RecommendAgentsOutputSchema,name=graphene.String(),department_id=graphene.Int(),domain_ids=graphene.List(graphene.Int), lang=graphene.String(), resolver = recommend_agents_query)
    fetch_favorite_agents = graphene.Field(FetchUserAssetsOutput,enterprise_id=graphene.String(required=True),lang=graphene.String(),resolver=fetch_user_assets)
    fetch_sections = graphene.Field(FetchCatalogOutput,resolver=fetch_sections)
    validateAgent = graphene.Field(ValidateAgentOutput,manifestFile=Upload(required=True),mcpManifestFile=Upload(), a2aManifestFile=Upload(),resolver=validate_agent) 
    validateA2AAgent = graphene.Field(ValidateA2AAgentOutput,manifestFile=Upload(required=True),a2aConfig=Upload(),resolver=validate_a2a_agent)
    invokeAgentRuntime = graphene.Field(InvokeAgentRuntimeOutputSchema, asset_id=graphene.String(required=True), agent_runtime_type=graphene.String(required=True), username=graphene.String(required=True), user_prompt=graphene.String(required=True), session_id=graphene.String(required=True), extra_variables=GenericScalar(), lang=graphene.String(), resolver=runtime_invocation_handler)
    fetchCatalogData = graphene.Field(FetchCatalogDataResponseType, lang=graphene.String(), resolver=fetch_catalog_data_resolver)
    fetchLeftNavCatalogData = graphene.Field(FetchLeftNavCatalogResponseType, lang=graphene.String(), resolver=fetch_left_nav_catalog_data_resolver)
    fetchDisplayCardItems = graphene.Field(FetchDisplayCardResponseType, lang=graphene.String(), resolver=fetch_display_card_resolver)
    fetchChatHistory = graphene.Field(ChatHistoryOutputSchema, session_id=graphene.String(required=True), asset_id=graphene.String(required=True), username=graphene.String(required=True), lang=graphene.String(), resolver=fetch_chat_history)
    fetchDepartmentCatalog = graphene.Field(FetchDepartmentCatalogResponseType,department_id=graphene.Int(required=True),lang=graphene.String(), resolver=fetch_department_catalog_resolver)
    fetchRegistryConfig = graphene.Field(FetchRegistryConfigOutput, resolver=fetch_registry_config_resolver)
    validateMcpAgent = graphene.Field(ValidateMcpOutput,manifestFile=Upload(required=True),mcpManifestFile=Upload(),resolver=validate_mcp)
    fetchDataProducts = graphene.Field(FetchDataProductsOutput, asset_id=graphene.String(), asset_ids=graphene.List(graphene.String), lang=graphene.String(), page=graphene.Int(), limit=graphene.Int(), catalog_id=graphene.Int(), catalog_data_id=graphene.Int(), audience=graphene.List(graphene.String), resolver=fetch_data_products_query)
    validateDataSkillsManifest = graphene.Field(ValidateDataSkillsManifestOutput,manifestFile=Upload(required=True),resolver=validate_dataskills_manifest)
    fetchDataProductContribution = graphene.Field(FetchDataProductContributionsOutputSchema,name=graphene.String(),departments=graphene.List(graphene.String),statuses=graphene.List(graphene.String),resolver=fetch_data_product_contributions)
    fetchManifestFromObjectStore = graphene.Field(FetchManifestFromObjectStoreResponseType, contribution_id=graphene.String(required=True), resolver=fetch_manifest_from_object_store)
    fetchAgentRunCounts = graphene.Field(FetchAgentRunCountsResponseType, asset_ids=graphene.List(graphene.String), resolver=fetch_agent_run_counts)

class Mutation(AdminAgentMutation,LlmConfigMutation,ProjectMutation,DBConnectionMutation,ComplianceCheckMutation,AppConfigMutation,AgentMutation,KeycloakAdminMutation, ValidationMutation,NavigationPaneMutation,RuntimeMutation,AuthAgentMutation,HierarchyNodeMutation,TenantMutation,ActivateNodeMutation,graphene.ObjectType):
    addCart = AddCartMutation.Field()
    removeCart = RemoveCartMutation.Field()
    saveContribution = SaveContributionMutation.Field()
    saveSkillContribution = SaveSkillContributionMutation.Field()
    savePluginContribution = SavePluginContributionMutation.Field()
    reviewSkillContribution = ReviewSkillContributionMutation.Field()
    reviewPluginContribution = ReviewPluginContributionMutation.Field()
    approvePluginContribution = ApprovePluginContributionMutation.Field()
    rejectPluginContribution = RejectPluginContributionMutation.Field()
    needsChangesPluginContribution = NeedsChangesPluginContributionMutation.Field()
    approveSkillContribution = ApproveSkillContributionMutation.Field()
    rejectSkillContribution = RejectSkillContributionMutation.Field()
    needsChangesSkillContribution = NeedsChangesSkillContributionMutation.Field()
    validateContribution = ValidateContributionMutation.Field()
    validateSkillContribution = ValidateSkillContributionMutation.Field()
    validatePluginContribution = ValidatePluginContributionMutation.Field()
    validateDeployedSkillContribution = ValidateDeployedSkillContributionMutation.Field()
    reviewContribution = ReviewContributionMutation.Field()
    approveContribution = ApproveContributionMutation.Field()
    rejectContribution = RejectContributionMutation.Field()
    needsChangesContribution = NeedsChangesContributionMutation.Field()
    scmconfig = SCMConfigMutation.Field()
    generateManifest = GenerateManifestMutation.Field()
    uploadManifest = UploadManifestMutation.Field()
    updateProvisionStatus = update_provision_status.Field()
    addVectorConfig = CreateVectorConfig.Field()
    validateVectorConfig = ValidateMilvus.Field()
    updateCatalogSettings = UpdateAssetTypes.Field()
    objectStorageValidation = ObjectStorageValidation.Field()
    ObjectStoreConfiguration = ObjectStoreConfiguration.Field()
    secretStoreDetailsValidation = SecretStoreValidation.Field()
    SaveSecretStoreDetails = SaveSecret.Field()
    checkout = CheckoutMutation.Field()
    kubernetesDeployment = KubernetesDeployment.Field()
    CreateRepoForImageSubmission = CreateRepoForImageSubmissionMutation.Field()
    add_favorite_asset = InsertFavoriteAssetMutation.Field()
    remove_favorite_asset = RemoveFavoriteAssetMutation.Field()
    editVectorConfig = EditVectorConfig.Field()
    deleteVectorConfig = DeleteVectorConfig.Field()
    addCatalog = AddCatalog.Field()
    addCatalogData = AddCatalogData.Field()
    saveCatalogData = SaveCatalogData.Field()
    checkSessionId = CheckSessionIdMutation.Field()
    updateDisplayCardItems = UpdateDisplayCardItems.Field()
    updateDepartmentCatalog = UpdateDepartmentCatalog.Field()
    updateApproveStatus = UpdateApproveStatusMutation.Field()
    packageUpdateApproveStatus = PackageUpdateApproveStatusMutation.Field()
    packageDeployment = PackageDeployment.Field()
    uploadCatalogPolicies = UploadCatalogPoliciesMutation.Field()
    uploadMcpWiki = UploadMcpWikiMutation.Field()
    uploadPluginWiki = UploadPluginWiki.Field()
    imageGenContribution = ImageGenContributionMutation.Field()
    deploySourceCodeContribution = DeploySourceCodeContributionMutation.Field()
    saveCustomRuntimeContribution = SaveCustomRuntimeContributionMutation.Field()
    activateAgentContribution = ActivateAgentContributionMutation.Field()
    activateSkillContribution = ActivateSkillContributionMutation.Field()
    activatePluginContribution = ActivatePluginContributionMutation.Field()
    saveMcpContribution = SaveMcpContribution.Field()
    reviewMcpContribution = ReviewMcpContributionMutation.Field()
    validateDeployedMcpContribution = ValidateDeployedMcpContributionMutation.Field()
    updateMcpStatusContribution = UpdateMcpStatusContribution.Field()
    activateMcpContribution = ActivateMcpContribution.Field()
    packageUpdateDeployStatus = PackageUpdateDeployStatusMutation.Field()
    addManifestToObjectStore = AddManifestToObjectStore.Field()
    approveDeployedAgent = ApproveDeployedAgentMutation.Field()
    testRegistryConnectivity = TestRegistryConnectivityMutation.Field()
    testImagePull = TestImagePullMutation.Field()
    testImagePush = TestImagePushMutation.Field()
    saveRegistryConfig = SaveRegistryConfigMutation.Field()
    manifestLanguageTranslation = ManifestLanguageTranslationMutation.Field()
    saveDataProductContribution = SaveDataProductContributionMutation.Field()
    addDataProductManifestToObjectStore = AddDataProductManifestToObjectStore.Field()
    updateDataProductContributionStatus = UpdateDataProductContributionStatusMutation.Field()
    activateDataProductContribution = ActivateDataProductContributionMutation.Field()
    cloneAndDownloadRepo = CloneAndDownloadRepo.Field()
    updateTenant = UpdateTenantMutation.Field()
    updateNode = UpdateNodeMutation.Field()
    attachEntity = AttachEntityMutation.Field()
    detachEntity = DetachEntityMutation.Field()
    incrementAgentRunCount = IncrementAgentRunCountMutation.Field()

schema = graphene.Schema(query=Query, mutation=Mutation) 
