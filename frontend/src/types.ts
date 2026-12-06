export type Scope = "PRIVATE" | "PROJECT_TEAM" | "DEPARTMENT" | "ORGANISATION";
export type Risk = "LOW" | "MEDIUM" | "HIGH";
export type SourceType = "USER_INPUT" | "SYNTHETIC_EXAMPLE";

export interface User {
  id: number; name: string; email: string; team: string; department: string;
  csrf_token?: string;
}

export interface Warning { category: string; level: Risk; rule: string; explanation: string; recommended_action: string; quote?: string }

export interface Nugget {
  id: number; input_id: number; title: string; content: string; topic_tags: string[];
  status: "PENDING" | "APPROVED"; sharing_scope: Scope; suggested_scope: Scope;
  risk_level: Risk; initial_risk_level: Risk; risk_flags: string[]; risk_explanation: Warning[];
  classification_ok: boolean; human_edited: boolean; extractor: string;
  suggested_title: string; suggested_content: string; suggested_tags: string[];
  approved_at: string | null; created_at: string; updated_at: string;
  source_type?: SourceType; source_reference?: string | null; source_title?: string | null;
  original_text?: string; input_created_at?: string; scope_reasons: string[];
}

export interface RepoItem {
  id: number; title: string; content: string; topic_tags: string[]; sharing_scope: Scope; risk_level: Risk;
  approved_at: string; human_edited: boolean; creator_name: string; team_name: string; department_id: number;
  department_name: string; source_type: SourceType; is_mine: boolean;
}

export interface ScopeOption { scope: Scope; label: string }
export interface Example { id: string; label: string; text: string }
export interface Meta { examples: Example[]; scopes: ScopeOption[] }

export interface ProvenanceStep { step: string; kind: string; at: string | null; detail: string; title?: string | null; text?: string | null; tags?: string[] }
export interface Provenance { viewer: "creator" | "reader"; steps: ProvenanceStep[]; events: Array<Record<string, string | number | null>> }
export interface AuditEvent {
  id: number; input_id: number | null; nugget_id: number | null; action: "CREATED" | "EDITED" | "APPROVED" | "REJECTED" | "SCOPE_CHANGED";
  previous_status: string | null; new_status: string | null; previous_scope: Scope | null; new_scope: Scope | null;
  reason: string | null; timestamp: string;
}
export interface Facets { topics: string[]; departments: [number, string][]; scopes: Scope[] }
