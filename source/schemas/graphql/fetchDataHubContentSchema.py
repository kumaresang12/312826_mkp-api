import graphene
import graphene
from graphene import String, Int, List, JSONString


class ComplianceCheck(graphene.ObjectType):
    name = String()
    status = String()
    details = JSONString()

class StoredFileContent(graphene.ObjectType):
    name = String()
    status = String()
    summary = String()
    checks = List(ComplianceCheck)

class StoredFileOutputSchema(graphene.ObjectType):
    statusCode = Int()
    statusMessage = String()
    data = graphene.Field(StoredFileContent)