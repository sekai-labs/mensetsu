pub mod detail;
pub mod list;

use mensetsu_contracts::models::{PipelinePhase, WorkspaceStatus};

pub fn status_presentation(status: WorkspaceStatus) -> (&'static str, &'static str) {
    match status {
        WorkspaceStatus::Ready => ("Ready", "badge badge-success"),
        WorkspaceStatus::Processing => ("Processing", "badge badge-warning"),
        WorkspaceStatus::Pending => ("Pending", "badge badge-neutral"),
        WorkspaceStatus::Failed => ("Failed", "badge badge-danger"),
    }
}

pub fn status_progress_class(status: WorkspaceStatus) -> &'static str {
    match status {
        WorkspaceStatus::Ready => "progress-fill is-ready",
        WorkspaceStatus::Processing => "progress-fill is-warning",
        WorkspaceStatus::Pending => "progress-fill is-pending",
        WorkspaceStatus::Failed => "progress-fill is-danger",
    }
}

pub fn phase_label(phase: PipelinePhase) -> &'static str {
    match phase {
        PipelinePhase::PreparingInput => "Preparing input",
        PipelinePhase::AnalyzingResume => "Analyzing résumé",
        PipelinePhase::ReadingJobDescription => "Reading job description",
        PipelinePhase::ResearchingCompany => "Researching company",
        PipelinePhase::ResearchingEngineeringEnvironment => "Researching engineering environment",
        PipelinePhase::ExtractingRoleRequirements => "Extracting role requirements",
        PipelinePhase::MappingResumeEvidence => "Mapping résumé evidence",
        PipelinePhase::ConstructingKnowledgeGraph => "Constructing knowledge graph",
        PipelinePhase::BuildingLearningPlan => "Building learning plan",
        PipelinePhase::GeneratingLessons => "Generating lessons",
        PipelinePhase::BuildingInterviewQuestionBook => "Building question book",
        PipelinePhase::FinalValidation => "Final validation",
        PipelinePhase::Ready => "Ready",
        PipelinePhase::Failed => "Failed",
    }
}

pub fn format_timestamp(value: &str) -> String {
    let trimmed = value.trim();
    match (trimmed.get(0..10), trimmed.get(11..16)) {
        (Some(date), Some(time)) => format!("{date} · {time}"),
        (Some(date), None) => date.to_string(),
        _ => trimmed.to_string(),
    }
}

pub fn focus_by_id(id: &str) {
    let script = format!("document.getElementById('{id}')?.focus();");
    let _ = dioxus::document::eval(&script);
}
