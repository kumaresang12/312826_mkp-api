# Client Project Context — Quick Reference

> **Last Updated:** <!-- Update this date when editing -->
> **Purpose:** Provides project context for anyone working on TDD authoring, integration design, or code review for the {{PROJECT_NAME}}.

<!-- INSTRUCTIONS: Replace all {{PLACEHOLDER}} tokens with your project values.
     Sections marked OPTIONAL can be left with placeholder text if not applicable. -->

---

## 1. About {{CLIENT_SHORT_CODE}}

### 1.1 Company Overview

<!-- INSTRUCTIONS: Fill in client company details. Remove rows that don't apply. -->

| Field | Details |
|---|---|
| **Full Name** | {{CLIENT_FULL_NAME}} |
| **Ticker** | {{CLIENT_TICKER}} |
| **Headquarters** | {{CLIENT_HQ}} |
| **Employees** | {{CLIENT_EMPLOYEES}} |
| **Parent** | {{CLIENT_PARENT}} |
| **Revenue** | {{CLIENT_REVENUE}} |

{{COMPANY_DESCRIPTION}}

### 1.2 Industry Context

<!-- INSTRUCTIONS: Describe the client's industry, sub-sectors, key customers, services, and trends. -->

| Aspect | Details |
|---|---|
| **Industry** | {{INDUSTRY}} |
| **Sub-sectors** | {{INDUSTRY_SUBSECTORS}} |
| **Key Customers** | <!-- Fill in --> |
| **Key Services** | <!-- Fill in --> |
| **Key Trends** | <!-- Fill in --> |

### 1.3 Business Operations

<!-- INSTRUCTIONS: Brief description of how the client operates (segments, revenue streams, scale). -->

<!-- Fill in business operations summary -->

### 1.4 Operations Context

<!-- INSTRUCTIONS: Describe country scope, ledger structure, languages, business units. -->

| Parameter | Details |
|---|---|
| **Countries** | <!-- Fill in --> |
| **Primary Ledger** | <!-- Fill in (e.g., 1 — US GAAP) --> |
| **Secondary Ledger** | <!-- Fill in (e.g., IFRS) or N/A --> |
| **Languages** | <!-- Fill in --> |
| **Business Units** | <!-- Fill in --> |

### 1.5 ERP Transformation Context

<!-- INSTRUCTIONS: Describe the current ERP, why it's being replaced, and what the migration covers. -->

The client is currently on {{LEGACY_ERP}}. The organization is migrating to {{TARGET_PLATFORM}} to support core business processes. <!-- Expand with project-specific details. -->

---

## 2. Project Overview

| Field | Details |
|---|---|
| **Client** | {{CLIENT_FULL_NAME}} ({{CLIENT_SHORT_CODE}}) |
| **Project Type** | {{PROJECT_TYPE}} — {{LEGACY_ERP}} to {{TARGET_PLATFORM}} |
| **Program** | {{PROJECT_NAME}} |
| **Modules in Scope** | {{MODULES_IN_SCOPE}} |
| **Implementation Duration** | {{IMPLEMENTATION_DURATION}} |
| **Current Phase** | Design (TDD authoring) |
| **Delivery Partner** | {{DELIVERY_PARTNER}} |

---

## 3. Solution Architecture

### Target Platform

<!-- INSTRUCTIONS: List all Oracle Cloud components in scope. Add or remove rows as needed. -->

| Component | Product | Details |
|---|---|---|
| **ERP** | Oracle ERP Cloud | <!-- e.g., Finance (GL, AP, AR, FA, Cash Mgmt, Tax) --> |
| **SCM** | Oracle SCM Cloud | <!-- e.g., Order Mgmt, Inventory, Procurement --> |
| **EPM** | Oracle EPM Cloud | <!-- e.g., FCCS, EDMCS, EPBCS --> |
| **Integration Middleware** | {{MIDDLEWARE}} | Orchestration, adapters, scheduling |
| **Reporting** | <!-- e.g., Tableau, Power BI, BIP/OTBI --> | <!-- Details --> |

### Integrating Third-Party Systems

<!-- INSTRUCTIONS: List all systems that integrate with Oracle Cloud. -->

| System | Purpose |
|---|---|
| {{LEGACY_ERP}} | Legacy ERP (source for data migration) |
| <!-- Add systems --> | <!-- Purpose --> |

---

## 4. Environments

<!-- INSTRUCTIONS: List all environments. Default: DEV, SIT, UAT, PROD. -->

| Environment | Purpose |
|---|---|
| **DEV** | Development & unit testing |
| **SIT** | System Integration Testing |
| **UAT** | User Acceptance Testing |
| **PROD** | Production |

---

## 5. Integration Landscape

### Scope

<!-- INSTRUCTIONS: Fill in counts or write TBD if unknown. -->

- **Total integrations:** {{TOTAL_INTEGRATIONS}}
- **Total reports:** {{TOTAL_REPORTS}}
- **Total conversions:** {{TOTAL_CONVERSIONS}}

### Known Integration Patterns

<!-- INSTRUCTIONS: List integration patterns used in this project. Common patterns shown below. -->

| Pattern | Description | Example |
|---|---|---|
| **Inbound FBDI** | File-based import via ImportBulkData | GL Journals, Balances |
| **Scheduled Batch** | OIC scheduler-triggered batch processing | Most inbound integrations |
| **REST API** | Real-time or near-real-time integrations | Order Management |
| **BIP Extract** | BI Publisher reports for reference data | Reference data extracts |

---

## 6. Stream & Module Reference

<!-- INSTRUCTIONS: List the process areas and Oracle modules in scope. -->

| Process Area | Modules |
|---|---|
| <!-- e.g., R2R --> | <!-- e.g., General Ledger, Intercompany, SLA --> |
| <!-- e.g., O2C --> | <!-- e.g., Order Management, Receivables --> |
| <!-- e.g., P2P --> | <!-- e.g., Payables, Payments, Purchasing --> |

### System Acronyms

<!-- INSTRUCTIONS: List system acronyms used in this project. -->

| Acronym | System |
|---|---|
| ERP | Oracle ERP Cloud |
| OIC | Oracle Integration Cloud |
| <!-- Add more --> | <!-- System name --> |

### Process Area Acronyms

| Acronym | Process |
|---|---|
| R2R | Record to Report |
| O2C | Order to Cash |
| P2P | Procure to Pay |
| <!-- Add more --> | <!-- Process name --> |

---

## 7. Document Governance

### Tools

| Tool | Purpose |
|---|---|
| <!-- e.g., Jira --> | <!-- Task tracking --> |
| <!-- e.g., Confluence --> | <!-- Documentation --> |
| <!-- e.g., SharePoint --> | <!-- Document repository --> |

### Document Naming Convention

Format: `{{DOC_NAME_PREFIX}} <ObjectCode> <Description> <Version>.<ext>`

| Document Type | TCM Code | Abbreviation |
|---|---|---|
| Technical Design | {{DOC_TCM_CODE}} | {{DOC_ABBREVIATION}} |
| Functional Design | P905 | FDD |

**Version flow:** `DRAFT v1a` → `DRAFT v1b` → ... → `ISSUED v1a` (baselined) → `ISSUED v1b` (with track changes)

---

## 8. Naming Conventions (Summary)

### Integration Naming

<!-- INSTRUCTIONS: Define the naming convention for integrations, identifiers, and packages. -->

| Element | Format | Example |
|---|---|---|
| **Name** (max 50 chars) | `<ObjectCode> <Verb> <Noun> <site>-<Source>-<Target>` | <!-- e.g., INT1001 Import GL Journals ECC-ERP --> |
| **Identifier** (max 32 chars) | Uppercase, underscores | <!-- e.g., INT1001_GL_JOURNALS_ECC_US_PUB --> |
| **Package** (max 50 chars) | `{{PACKAGE_PREFIX}}.<objectcode>` (lowercase) | <!-- e.g., com.acme.int1001 --> |
| **Object Code** (max 7 chars) | `{{OBJECT_CODE_FORMAT}}` | <!-- e.g., INT4003 --> |

---

## 9. Security & Access

<!-- INSTRUCTIONS: Describe the security and access model. Common items listed below. -->

| Area | Details |
|---|---|
| **GRC** | <!-- e.g., Oracle RMC — AAC, AFC --> |
| **Custom Job Roles** | <!-- Custom role design notes --> |
| **Authentication** | <!-- e.g., MFA/SSO/IAM integration --> |
| **Compliance** | <!-- e.g., SOX and GDPR compliance --> |

---

## 10. Team & Roles

<!-- INSTRUCTIONS: List key team members and roles. OPTIONAL — can be filled in later. -->

| Role | Name | Notes |
|---|---|---|
| {{TEAM_MEMBERS}} | | |

---

## 11. Working Notes & Constraints

<!-- INSTRUCTIONS: List project-specific constraints, assumptions, and notes that affect design. -->

{{WORKING_NOTES}}
