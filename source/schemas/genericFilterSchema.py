"""
Generic Filter Schema for dynamic query parameters
This module provides flexible filtering capabilities without hardcoding parameters
"""

from typing import Optional, List, Dict, Any, Union
from pydantic import BaseModel, Field
from enum import Enum


class FilterOperator(str, Enum):
    """Supported filter operators"""
    EQUALS = "eq"
    NOT_EQUALS = "ne"
    GREATER_THAN = "gt"
    GREATER_THAN_EQUALS = "gte"
    LESS_THAN = "lt"
    LESS_THAN_EQUALS = "lte"
    IN = "in"
    NOT_IN = "not_in"
    CONTAINS = "contains"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"
    IS_NULL = "is_null"
    IS_NOT_NULL = "is_not_null"
    BETWEEN = "between"
    ARRAY_CONTAINS = "array_contains"
    ARRAY_OVERLAP = "array_overlap"


class SortOrder(str, Enum):
    """Sort order options"""
    ASC = "asc"
    DESC = "desc"


class FilterCondition(BaseModel):
    """Individual filter condition"""
    field: str = Field(..., description="Field name to filter on")
    operator: FilterOperator = Field(FilterOperator.EQUALS, description="Filter operator")
    value: Optional[Union[str, int, float, bool, List[Any]]] = Field(None, description="Filter value")

    class Config:
        use_enum_values = True


class SortField(BaseModel):
    """Sort field specification"""
    field: str = Field(..., description="Field name to sort by")
    order: SortOrder = Field(SortOrder.ASC, description="Sort order")

    class Config:
        use_enum_values = True


class GenericFilter(BaseModel):
    """Generic filter model for flexible querying"""
    filters: Optional[List[FilterCondition]] = Field(None, description="List of filter conditions")
    sort: Optional[List[SortField]] = Field(None, description="List of sort fields")
    page: Optional[int] = Field(1, ge=1, description="Page number")
    limit: Optional[int] = Field(None, ge=1, le=1000, description="Items per page")

    class Config:
        use_enum_values = True


class GraphQLFilterInput(BaseModel):
    """GraphQL compatible filter input"""
    filters: Optional[str] = Field(None, description="JSON string of filter conditions")
    sort: Optional[str] = Field(None, description="JSON string of sort fields")
    page: Optional[int] = Field(1, ge=1)
    limit: Optional[int] = Field(None, ge=1, le=1000)
