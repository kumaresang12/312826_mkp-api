"""
Generic Query Builder Service
Dynamically builds SQL queries from generic filter parameters
"""

from typing import List, Tuple, Any, Dict, Optional
from schemas.genericFilterSchema import FilterCondition, FilterOperator, SortField


class QueryBuilder:
    """Build SQL queries dynamically from generic filters"""

    def __init__(self, table_name: str, table_alias: str = "t"):
        self.table_name = table_name
        self.table_alias = table_alias
        self.params = []
        self.where_clauses = []
        self.sort_clauses = []

    def add_base_condition(self, condition: str, *params):
        """Add a base WHERE condition (e.g., for active/published flags)"""
        if params:
            # Adjust parameter placeholders
            start_idx = len(self.params) + 1
            formatted_condition = condition
            for i, param in enumerate(params):
                placeholder = f"${start_idx + i}"
                formatted_condition = formatted_condition.replace(f"${i + 1}", placeholder, 1)
                self.params.append(param)
            self.where_clauses.append(formatted_condition)
        else:
            self.where_clauses.append(condition)

    def build_filter_conditions(self, filters: List[FilterCondition], field_mapping: Optional[Dict[str, str]] = None):
        """
        Build WHERE clauses from filter conditions

        Args:
            filters: List of filter conditions
            field_mapping: Optional dict to map API field names to DB column names
        """
        if not filters:
            return

        field_mapping = field_mapping or {}

        for filter_cond in filters:
            db_field = field_mapping.get(filter_cond.field, filter_cond.field)
            column = f"{self.table_alias}.{db_field}"

            clause = self._build_filter_clause(column, filter_cond)
            if clause:
                self.where_clauses.append(clause)

    def _build_filter_clause(self, column: str, filter_cond: FilterCondition) -> Optional[str]:
        """Build a single filter clause"""
        op = filter_cond.operator
        value = filter_cond.value
        param_idx = len(self.params) + 1

        if op == FilterOperator.EQUALS:
            self.params.append(value)
            return f"{column} = ${param_idx}"

        elif op == FilterOperator.NOT_EQUALS:
            self.params.append(value)
            return f"{column} != ${param_idx}"

        elif op == FilterOperator.GREATER_THAN:
            self.params.append(value)
            return f"{column} > ${param_idx}"

        elif op == FilterOperator.GREATER_THAN_EQUALS:
            self.params.append(value)
            return f"{column} >= ${param_idx}"

        elif op == FilterOperator.LESS_THAN:
            self.params.append(value)
            return f"{column} < ${param_idx}"

        elif op == FilterOperator.LESS_THAN_EQUALS:
            self.params.append(value)
            return f"{column} <= ${param_idx}"

        elif op == FilterOperator.IN:
            if isinstance(value, list):
                self.params.append(value)
                # Handle different data types
                if value and isinstance(value[0], str):
                    return f"{column}::text = ANY(${param_idx}::text[])"
                else:
                    return f"{column} = ANY(${param_idx})"

        elif op == FilterOperator.NOT_IN:
            if isinstance(value, list):
                self.params.append(value)
                if value and isinstance(value[0], str):
                    return f"{column}::text != ALL(${param_idx}::text[])"
                else:
                    return f"{column} != ALL(${param_idx})"

        elif op == FilterOperator.CONTAINS:
            self.params.append(f"%{value}%")
            return f"{column}::text ILIKE ${param_idx}"

        elif op == FilterOperator.STARTS_WITH:
            self.params.append(f"{value}%")
            return f"{column}::text ILIKE ${param_idx}"

        elif op == FilterOperator.ENDS_WITH:
            self.params.append(f"%{value}")
            return f"{column}::text ILIKE ${param_idx}"

        elif op == FilterOperator.IS_NULL:
            return f"{column} IS NULL"

        elif op == FilterOperator.IS_NOT_NULL:
            return f"{column} IS NOT NULL"

        elif op == FilterOperator.BETWEEN:
            if isinstance(value, list) and len(value) == 2:
                self.params.extend(value)
                return f"{column} BETWEEN ${param_idx} AND ${param_idx + 1}"

        elif op == FilterOperator.ARRAY_CONTAINS:
            self.params.append(value)
            return f"${param_idx} = ANY({column})"

        elif op == FilterOperator.ARRAY_OVERLAP:
            if isinstance(value, list):
                self.params.append(value)
                return f"{column} && ${param_idx}"

        return None

    def build_sort_clauses(self, sort_fields: List[SortField], field_mapping: Optional[Dict[str, str]] = None):
        """Build ORDER BY clauses from sort fields"""
        if not sort_fields:
            return

        field_mapping = field_mapping or {}

        for sort_field in sort_fields:
            db_field = field_mapping.get(sort_field.field, sort_field.field)
            column = f"{self.table_alias}.{db_field}"
            order = sort_field.order.upper()
            self.sort_clauses.append(f"{column} {order}")

    def get_where_clause(self) -> str:
        """Get the complete WHERE clause"""
        if not self.where_clauses:
            return ""
        return " AND ".join(self.where_clauses)

    def get_sort_clause(self) -> str:
        """Get the complete ORDER BY clause"""
        if not self.sort_clauses:
            return ""
        return ", ".join(self.sort_clauses)

    def get_params(self) -> List[Any]:
        """Get all query parameters"""
        return self.params

    def build_count_query(self, base_select: Optional[str] = None) -> str:
        """Build a COUNT query"""
        where_clause = self.get_where_clause()

        if base_select:
            # For complex queries with joins
            return f"{base_select} WHERE {where_clause}" if where_clause else base_select
        else:
            # Simple count
            query = f"SELECT COUNT(*) FROM {self.table_name} {self.table_alias}"
            if where_clause:
                query += f" WHERE {where_clause}"
            return query

    def build_select_query(
        self, 
        select_fields: str = "*", 
        joins: Optional[str] = None,
        group_by: Optional[str] = None
    ) -> str:
        """Build a SELECT query"""
        query = f"SELECT {select_fields} FROM {self.table_name} {self.table_alias}"

        if joins:
            query += f" {joins}"

        where_clause = self.get_where_clause()
        if where_clause:
            query += f" WHERE {where_clause}"

        if group_by:
            query += f" GROUP BY {group_by}"

        sort_clause = self.get_sort_clause()
        if sort_clause:
            query += f" ORDER BY {sort_clause}"

        return query

    def add_pagination(self, query: str, page: int, limit: Optional[int]) -> Tuple[str, List[Any]]:
        """Add pagination to query"""
        if limit is None:
            return query, []

        offset = (page - 1) * limit
        param_idx = len(self.params) + 1

        paginated_query = f"{query} LIMIT ${param_idx} OFFSET ${param_idx + 1}"
        pagination_params = [limit, offset]

        return paginated_query, pagination_params


def parse_filters_from_json(filter_json: Optional[str]) -> List[FilterCondition]:
    """Parse filter conditions from JSON string"""
    if not filter_json:
        return []

    import json
    try:
        filters_data = json.loads(filter_json)
        return [FilterCondition(**f) for f in filters_data]
    except (json.JSONDecodeError, ValueError) as e:
        raise ValueError(f"Invalid filter JSON: {str(e)}")


def parse_sort_from_json(sort_json: Optional[str]) -> List[SortField]:
    """Parse sort fields from JSON string"""
    if not sort_json:
        return []

    import json
    try:
        sort_data = json.loads(sort_json)
        return [SortField(**s) for s in sort_data]
    except (json.JSONDecodeError, ValueError) as e:
        raise ValueError(f"Invalid sort JSON: {str(e)}")
