use serde::{Deserialize, Serialize};
use utoipa::ToSchema;

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct KnowledgeSkillNode {
    pub id: String,
    pub name: String,
    pub slug: String,
    pub category: String,
    pub candidate_status: String,
    pub importance: String,
    #[serde(default)]
    pub description: Option<String>,
    #[serde(default)]
    pub created_at: Option<String>,
    #[serde(default)]
    pub updated_at: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct KnowledgeEdge {
    pub source: String,
    pub target: String,
    pub relation: String,
}
