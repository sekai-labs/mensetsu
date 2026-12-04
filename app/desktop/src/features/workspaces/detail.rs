use super::{
    focus_by_id, format_timestamp, phase_label, status_presentation, status_progress_class,
};
use crate::services::api::ApiService;
use crate::ui::test_ids::test_ids;
use dioxus::prelude::*;
use mensetsu_contracts::models::{
    CompanyDossierResponseDto, InterviewQuestion, LearningUnit, MatchAnalysis, QuestionDifficulty,
    WorkspaceResponseDto,
};

fn matches_question_difficulty(difficulty: QuestionDifficulty, filter: &str) -> bool {
    match filter {
        "all" => true,
        "beginner" => difficulty == QuestionDifficulty::Easy,
        "intermediate" => difficulty == QuestionDifficulty::Medium,
        "advanced" => difficulty == QuestionDifficulty::Hard,
        _ => false,
    }
}

fn difficulty_presentation(difficulty: QuestionDifficulty) -> (&'static str, &'static str) {
    match difficulty {
        QuestionDifficulty::Easy => ("Foundational", "badge badge-neutral"),
        QuestionDifficulty::Medium => ("Intermediate", "badge badge-warning"),
        QuestionDifficulty::Hard => ("Advanced", "badge badge-accent"),
    }
}

fn category_label(category: mensetsu_contracts::models::QuestionCategory) -> String {
    category.to_string().replace('_', " ")
}

fn evidence_ids_text(ids: &Option<Option<Vec<String>>>) -> String {
    ids.as_ref()
        .and_then(|inner| inner.as_ref())
        .filter(|list| !list.is_empty())
        .map(|list| list.join(", "))
        .unwrap_or_else(|| "—".to_string())
}

fn register_loading(label: &'static str) -> Element {
    rsx! {
        div {
            class: "register-state",
            role: "status",
            "aria-label": "{label}",
            div { class: "skeleton skeleton-line", style: "width: 42%;" }
            div { class: "skeleton skeleton-line", style: "width: 72%;" }
            div { class: "skeleton skeleton-line", style: "width: 58%;" }
            span { class: "visually-hidden", "{label}…" }
        }
    }
}

fn register_error(title: &'static str, detail: String, on_retry: EventHandler<()>) -> Element {
    rsx! {
        div { class: "error-banner", role: "alert",
            strong { style: "display: block; margin-bottom: 2px;", "{title}" }
            div { "{detail}" }
            button {
                class: "secondary button-compact",
                style: "margin-top: 8px;",
                onclick: move |_| on_retry.call(()),
                "Try again"
            }
        }
    }
}

fn register_empty(title: &'static str, detail: &'static str) -> Element {
    rsx! {
        div { class: "register-state",
            strong { style: "display: block; margin-bottom: 4px;", "{title}" }
            span { "{detail}" }
        }
    }
}

fn tab_dom_id(tab: &str) -> &'static str {
    match tab {
        "overview" => test_ids::DETAIL_TAB_OVERVIEW,
        "match" => test_ids::DETAIL_TAB_MATCH,
        "company" => test_ids::DETAIL_TAB_COMPANY,
        "learning" => test_ids::DETAIL_TAB_LEARNING,
        _ => test_ids::DETAIL_TAB_QUESTIONS,
    }
}

#[cfg(test)]
mod tests {
    use super::matches_question_difficulty;
    use mensetsu_contracts::models::QuestionDifficulty;

    #[test]
    fn maps_difficulty_filters_to_contract_values() {
        assert!(matches_question_difficulty(
            QuestionDifficulty::Easy,
            "beginner"
        ));
        assert!(matches_question_difficulty(
            QuestionDifficulty::Medium,
            "intermediate"
        ));
        assert!(matches_question_difficulty(
            QuestionDifficulty::Hard,
            "advanced"
        ));
        assert!(!matches_question_difficulty(
            QuestionDifficulty::Hard,
            "beginner"
        ));
        assert!(!matches_question_difficulty(
            QuestionDifficulty::Easy,
            "unknown"
        ));
    }
}

#[derive(Props, Clone, PartialEq)]
pub struct WorkspaceDetailProps {
    pub api: ApiService,
    pub workspace_id: String,
    pub workspace_title: String,
    pub on_back: EventHandler<()>,
}

#[component]
pub fn WorkspaceDetailView(props: WorkspaceDetailProps) -> Element {
    let mut active_tab = use_signal(|| "overview".to_string());
    let mut questions_difficulty = use_signal(|| "all".to_string());
    let mut toggling_lesson = use_signal(|| Option::<String>::None);

    let mut workspace_data = use_signal(|| Option::<WorkspaceResponseDto>::None);
    let mut match_data = use_signal(|| Option::<MatchAnalysis>::None);
    let mut company_data = use_signal(|| Option::<CompanyDossierResponseDto>::None);
    let mut learning_data = use_signal(|| Option::<Vec<LearningUnit>>::None);
    let mut questions_data = use_signal(|| Option::<Vec<InterviewQuestion>>::None);

    let mut workspace_error = use_signal(|| Option::<String>::None);
    let mut match_error = use_signal(|| Option::<String>::None);
    let mut company_error = use_signal(|| Option::<String>::None);
    let mut learning_error = use_signal(|| Option::<String>::None);
    let mut questions_error = use_signal(|| Option::<String>::None);

    let api = props.api.clone();
    let ws_id = props.workspace_id.clone();

    let load_workspace = {
        let api = api.clone();
        let ws_id = ws_id.clone();
        Callback::new(move |()| {
            workspace_error.set(None);
            let api = api.clone();
            let ws_id = ws_id.clone();
            spawn(async move {
                match api.get_workspace(&ws_id).await {
                    Ok(workspace) => workspace_data.set(Some(workspace)),
                    Err(error) => workspace_error.set(Some(error.to_string())),
                }
            });
        })
    };

    let load_match = {
        let api = api.clone();
        let ws_id = ws_id.clone();
        Callback::new(move |()| {
            match_error.set(None);
            let api = api.clone();
            let ws_id = ws_id.clone();
            spawn(async move {
                match api.get_workspace_match(&ws_id).await {
                    Ok(analysis) => match_data.set(Some(analysis)),
                    Err(error) => match_error.set(Some(error.to_string())),
                }
            });
        })
    };

    let load_company = {
        let api = api.clone();
        let ws_id = ws_id.clone();
        Callback::new(move |()| {
            company_error.set(None);
            let api = api.clone();
            let ws_id = ws_id.clone();
            spawn(async move {
                match api.get_workspace_company(&ws_id).await {
                    Ok(dossier) => company_data.set(Some(dossier)),
                    Err(error) => company_error.set(Some(error.to_string())),
                }
            });
        })
    };

    let load_learning = {
        let api = api.clone();
        let ws_id = ws_id.clone();
        Callback::new(move |()| {
            learning_error.set(None);
            let api = api.clone();
            let ws_id = ws_id.clone();
            spawn(async move {
                match api.get_workspace_learning(&ws_id).await {
                    Ok(units) => learning_data.set(Some(units)),
                    Err(error) => learning_error.set(Some(error.to_string())),
                }
            });
        })
    };

    let load_questions = {
        let api = api.clone();
        let ws_id = ws_id.clone();
        Callback::new(move |()| {
            questions_error.set(None);
            let api = api.clone();
            let ws_id = ws_id.clone();
            spawn(async move {
                match api.get_workspace_questions(&ws_id).await {
                    Ok(questions) => questions_data.set(Some(questions)),
                    Err(error) => questions_error.set(Some(error.to_string())),
                }
            });
        })
    };

    use_effect(move || {
        load_workspace.call(());
        load_match.call(());
        load_company.call(());
        load_learning.call(());
        load_questions.call(());
    });

    let handle_toggle_lesson = {
        let api = api.clone();
        let ws_id = ws_id.clone();
        move |lesson_id: String| {
            if toggling_lesson.read().is_some() {
                return;
            }
            toggling_lesson.set(Some(lesson_id.clone()));
            learning_error.set(None);
            let api = api.clone();
            let ws_id = ws_id.clone();
            spawn(async move {
                match api.toggle_learning_unit(&ws_id, &lesson_id).await {
                    Ok(()) => match api.get_workspace_learning(&ws_id).await {
                        Ok(units) => learning_data.set(Some(units)),
                        Err(error) => learning_error.set(Some(format!(
                            "Lesson state was saved, but the learning register could not refresh: {error}"
                        ))),
                    },
                    Err(error) => {
                        learning_error.set(Some(format!("Could not update lesson state: {error}")))
                    }
                }
                toggling_lesson.set(None);
            });
        }
    };

    let cur_tab = active_tab.read().clone();
    let current_diff = questions_difficulty.read().clone();
    let filtered_questions: Vec<InterviewQuestion> = questions_data
        .read()
        .as_ref()
        .map(|questions| {
            questions
                .iter()
                .filter(|q| matches_question_difficulty(q.difficulty, &current_diff))
                .cloned()
                .collect()
        })
        .unwrap_or_default();

    let match_loaded = match_data.read().is_some();
    let company_loaded = company_data.read().is_some();
    let learning_loaded = learning_data.read().is_some();
    let questions_loaded = questions_data.read().is_some();
    let match_error_present = match_error.read().is_some();
    let company_error_present = company_error.read().is_some();
    let learning_error_present = learning_error.read().is_some();
    let questions_error_present = questions_error.read().is_some();

    let (match_strengths, match_gaps) = match_data
        .read()
        .as_ref()
        .map(|analysis| (analysis.strengths.len(), analysis.gaps.len()))
        .unwrap_or((0, 0));
    let match_score = match_data
        .read()
        .as_ref()
        .map(|analysis| (analysis.overall_match_ratio * 100.0).clamp(0.0, 100.0).round() as i64)
        .unwrap_or(0);
    let learning_total = learning_data
        .read()
        .as_ref()
        .map(|units| units.len())
        .unwrap_or(0);
    let learning_completed = learning_data
        .read()
        .as_ref()
        .map(|units| {
            units
                .iter()
                .filter(|unit| unit.completed.unwrap_or(false))
                .count()
        })
        .unwrap_or(0);
    let question_total = questions_data
        .read()
        .as_ref()
        .map(|questions| questions.len())
        .unwrap_or(0);

    let match_index_state = if match_loaded {
        format!("{match_strengths} strengths · {match_gaps} gaps")
    } else if match_error_present {
        "Unavailable".to_string()
    } else {
        "Loading".to_string()
    };
    let company_index_state = if company_loaded {
        "Dossier loaded".to_string()
    } else if company_error_present {
        "Unavailable".to_string()
    } else {
        "Loading".to_string()
    };
    let learning_index_state = if learning_loaded {
        format!("{learning_completed} of {learning_total} complete")
    } else if learning_error_present {
        "Unavailable".to_string()
    } else {
        "Loading".to_string()
    };
    let questions_index_state = if questions_loaded {
        format!("{question_total} questions")
    } else if questions_error_present {
        "Unavailable".to_string()
    } else {
        "Loading".to_string()
    };

    let tab_order = ["overview", "match", "company", "learning", "questions"];
    let handle_tab_key = Callback::new(move |evt: KeyboardEvent| {
        let current = active_tab.read().clone();
        let index = tab_order
            .iter()
            .position(|tab| *tab == current)
            .unwrap_or(0);
        let next = match evt.key() {
            Key::ArrowRight => Some((index + 1) % tab_order.len()),
            Key::ArrowLeft => Some((index + tab_order.len() - 1) % tab_order.len()),
            Key::Home => Some(0),
            Key::End => Some(tab_order.len() - 1),
            _ => None,
        };
        if let Some(next_index) = next {
            evt.prevent_default();
            let next_tab = tab_order[next_index];
            active_tab.set(next_tab.to_string());
            focus_by_id(tab_dom_id(next_tab));
        }
    });

    rsx! {
        div {
            class: "app-layout",
            id: "{test_ids::DETAIL_VIEW}",
            "data-testid": "{test_ids::DETAIL_VIEW}",

            header { class: "app-header",
                div { class: "detail-header-left",
                    button {
                        class: "secondary",
                        id: "{test_ids::DETAIL_BACK_BUTTON}",
                        "data-testid": "{test_ids::DETAIL_BACK_BUTTON}",
                        onclick: move |_| props.on_back.call(()),
                        "← Back"
                    }
                    div { class: "app-header-titles",
                        p { class: "eyebrow", "Field notebook · role-fit dossier" }
                        div { class: "detail-title-row",
                            h1 {
                                class: "title-2",
                                id: "{test_ids::DETAIL_TITLE_LABEL}",
                                "data-testid": "{test_ids::DETAIL_TITLE_LABEL}",
                                "{props.workspace_title}"
                            }
                            if let Some(workspace) = workspace_data.read().as_ref() {
                                span {
                                    class: "{status_presentation(workspace.status).1}",
                                    "{status_presentation(workspace.status).0}"
                                }
                            }
                        }
                        p { class: "detail-subtitle mono", "Workspace {props.workspace_id}" }
                    }
                }
                div { class: "app-header-actions",
                    if let Some(workspace) = workspace_data.read().as_ref() {
                        span { class: "dim-label mono", "Updated {format_timestamp(&workspace.updated_at)}" }
                    }
                    button {
                        class: "secondary",
                        onclick: move |_| {
                            load_workspace.call(());
                            load_match.call(());
                            load_company.call(());
                            load_learning.call(());
                            load_questions.call(());
                        },
                        "Refresh"
                    }
                }
            }

            div { class: "tabs-shell",
                div { class: "tabs", role: "tablist", "aria-label": "Workspace registers",
                    button {
                        class: if cur_tab == "overview" { "tab-btn active" } else { "tab-btn" },
                        role: "tab",
                        id: "{test_ids::DETAIL_TAB_OVERVIEW}",
                        "data-testid": "{test_ids::DETAIL_TAB_OVERVIEW}",
                        "aria-selected": if cur_tab == "overview" { "true" } else { "false" },
                        "aria-controls": "{test_ids::DETAIL_TAB_OVERVIEW}_panel",
                        tabindex: if cur_tab == "overview" { "0" } else { "-1" },
                        onclick: move |_| active_tab.set("overview".to_string()),
                        onkeydown: handle_tab_key,
                        "Overview"
                    }
                    button {
                        class: if cur_tab == "match" { "tab-btn active" } else { "tab-btn" },
                        role: "tab",
                        id: "{test_ids::DETAIL_TAB_MATCH}",
                        "data-testid": "{test_ids::DETAIL_TAB_MATCH}",
                        "aria-selected": if cur_tab == "match" { "true" } else { "false" },
                        "aria-controls": "{test_ids::DETAIL_TAB_MATCH}_panel",
                        tabindex: if cur_tab == "match" { "0" } else { "-1" },
                        onclick: move |_| active_tab.set("match".to_string()),
                        onkeydown: handle_tab_key,
                        "Match"
                    }
                    button {
                        class: if cur_tab == "company" { "tab-btn active" } else { "tab-btn" },
                        role: "tab",
                        id: "{test_ids::DETAIL_TAB_COMPANY}",
                        "data-testid": "{test_ids::DETAIL_TAB_COMPANY}",
                        "aria-selected": if cur_tab == "company" { "true" } else { "false" },
                        "aria-controls": "{test_ids::DETAIL_TAB_COMPANY}_panel",
                        tabindex: if cur_tab == "company" { "0" } else { "-1" },
                        onclick: move |_| active_tab.set("company".to_string()),
                        onkeydown: handle_tab_key,
                        "Company"
                    }
                    button {
                        class: if cur_tab == "learning" { "tab-btn active" } else { "tab-btn" },
                        role: "tab",
                        id: "{test_ids::DETAIL_TAB_LEARNING}",
                        "data-testid": "{test_ids::DETAIL_TAB_LEARNING}",
                        "aria-selected": if cur_tab == "learning" { "true" } else { "false" },
                        "aria-controls": "{test_ids::DETAIL_TAB_LEARNING}_panel",
                        tabindex: if cur_tab == "learning" { "0" } else { "-1" },
                        onclick: move |_| active_tab.set("learning".to_string()),
                        onkeydown: handle_tab_key,
                        "Learning"
                    }
                    button {
                        class: if cur_tab == "questions" { "tab-btn active" } else { "tab-btn" },
                        role: "tab",
                        id: "{test_ids::DETAIL_TAB_QUESTIONS}",
                        "data-testid": "{test_ids::DETAIL_TAB_QUESTIONS}",
                        "aria-selected": if cur_tab == "questions" { "true" } else { "false" },
                        "aria-controls": "{test_ids::DETAIL_TAB_QUESTIONS}_panel",
                        tabindex: if cur_tab == "questions" { "0" } else { "-1" },
                        onclick: move |_| active_tab.set("questions".to_string()),
                        onkeydown: handle_tab_key,
                        "Questions"
                    }
                }
            }

            main { class: "app-content",
                if cur_tab == "overview" {
                    section {
                        class: "detail-panel",
                        role: "tabpanel",
                        id: "{test_ids::DETAIL_TAB_OVERVIEW}_panel",
                        "aria-labelledby": "{test_ids::DETAIL_TAB_OVERVIEW}",
                        tabindex: "0",
                        div { class: "register-stack",
                            div { class: "register-section",
                                div { class: "register-heading",
                                    div {
                                        p { class: "eyebrow", "Role-fit ledger" }
                                        h2 { class: "register-title", "Workspace register" }
                                        p { class: "register-copy", "The source record for this role, kept separate from the evidence registers below." }
                                    }
                                    if let Some(workspace) = workspace_data.read().as_ref() {
                                        span {
                                            class: "{status_presentation(workspace.status).1}",
                                            "{status_presentation(workspace.status).0}"
                                        }
                                    }
                                }
                                if let Some(error) = workspace_error.read().as_ref() {
                                    {register_error(
                                        "Could not load the workspace record",
                                        error.clone(),
                                        load_workspace,
                                    )}
                                } else if let Some(workspace) = workspace_data.read().as_ref() {
                                    dl { class: "ledger-facts",
                                        div { class: "ledger-fact",
                                            dt { "Status" }
                                            dd {
                                                span {
                                                    class: "{status_presentation(workspace.status).1}",
                                                    "{status_presentation(workspace.status).0}"
                                                }
                                            }
                                        }
                                        div { class: "ledger-fact",
                                            dt { "Pipeline phase" }
                                            dd { "{phase_label(workspace.current_phase)}" }
                                        }
                                        div { class: "ledger-fact ledger-fact-wide",
                                            dt { "Preparation progress" }
                                            dd {
                                                div { class: "progress-row",
                                                    div {
                                                        class: "progress-track",
                                                        role: "progressbar",
                                                        "aria-label": "Preparation progress",
                                                        "aria-valuemin": "0",
                                                        "aria-valuemax": "100",
                                                        "aria-valuenow": "{workspace.progress_percent.clamp(0, 100)}",
                                                        span {
                                                            class: "{status_progress_class(workspace.status)}",
                                                            style: "width: {workspace.progress_percent.clamp(0, 100)}%;",
                                                        }
                                                    }
                                                    span { class: "progress-value mono", "{workspace.progress_percent.clamp(0, 100)}%" }
                                                }
                                            }
                                        }
                                        if let Some(seniority) = workspace.seniority.flatten() {
                                            div { class: "ledger-fact",
                                                dt { "Seniority" }
                                                dd { "{seniority}" }
                                            }
                                        }
                                        if let Some(objective) = workspace
                                            .current_objective
                                            .as_ref()
                                            .and_then(|value| value.as_ref())
                                        {
                                            div { class: "ledger-fact ledger-fact-wide",
                                                dt { "Current objective" }
                                                dd { "{objective}" }
                                            }
                                        }
                                        div { class: "ledger-fact",
                                            dt { "Created" }
                                            dd { class: "mono", "{format_timestamp(&workspace.created_at)}" }
                                        }
                                        div { class: "ledger-fact",
                                            dt { "Updated" }
                                            dd { class: "mono", "{format_timestamp(&workspace.updated_at)}" }
                                        }
                                        div { class: "ledger-fact ledger-fact-wide",
                                            dt { "Workspace ID" }
                                            dd { class: "mono", "{workspace.id}" }
                                        }
                                    }
                                } else {
                                    {register_loading("Loading workspace record")}
                                }
                            }

                            div { class: "register-section",
                                div { class: "register-heading",
                                    div {
                                        p { class: "eyebrow", "Register index" }
                                        h2 { class: "register-title", "Evidence and preparation" }
                                        p { class: "register-copy", "Open a register to inspect its sourced findings. Counts below are loaded records, not estimates." }
                                    }
                                }
                                div { class: "register-index",
                                    button {
                                        class: "register-index-row",
                                        onclick: move |_| active_tab.set("match".to_string()),
                                        span { class: "register-index-title", "Match ledger" }
                                        span { class: "register-index-state mono", "{match_index_state}" }
                                    }
                                    button {
                                        class: "register-index-row",
                                        onclick: move |_| active_tab.set("company".to_string()),
                                        span { class: "register-index-title", "Company dossier" }
                                        span { class: "register-index-state mono", "{company_index_state}" }
                                    }
                                    button {
                                        class: "register-index-row",
                                        onclick: move |_| active_tab.set("learning".to_string()),
                                        span { class: "register-index-title", "Learning plan" }
                                        span { class: "register-index-state mono", "{learning_index_state}" }
                                    }
                                    button {
                                        class: "register-index-row",
                                        onclick: move |_| active_tab.set("questions".to_string()),
                                        span { class: "register-index-title", "Question book" }
                                        span { class: "register-index-state mono", "{questions_index_state}" }
                                    }
                                }
                            }
                        }
                    }
                }

                if cur_tab == "match" {
                    section {
                        class: "detail-panel",
                        role: "tabpanel",
                        id: "{test_ids::DETAIL_TAB_MATCH}_panel",
                        "aria-labelledby": "{test_ids::DETAIL_TAB_MATCH}",
                        tabindex: "0",
                        if let Some(error) = match_error.read().as_ref() {
                            {register_error(
                                "Could not load the match ledger",
                                error.clone(),
                                load_match,
                            )}
                        } else if let Some(analysis) = match_data.read().as_ref() {
                            div { class: "register-stack",
                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Assessment" }
                                            h2 { class: "register-title", "Overall match" }
                                            p { class: "register-copy", "The score is the stored assessment for this workspace. Evidence rows keep the source quotation beside the skill." }
                                        }
                                    }
                                    div { class: "ledger-score-block",
                                        div {
                                            id: "{test_ids::MATCH_RATIO_LABEL}",
                                            "data-testid": "{test_ids::MATCH_RATIO_LABEL}",
                                            class: "ledger-score",
                                            "{match_score}%"
                                        }
                                        progress {
                                            class: "score-meter",
                                            value: "{match_score}",
                                            max: "100",
                                            "aria-label": "Overall match score",
                                        }
                                    }
                                }

                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Evidence register" }
                                            h3 { class: "register-title", "Strengths" }
                                        }
                                        span { class: "classification classification-evidence", "Candidate evidence" }
                                    }
                                    if analysis.strengths.is_empty() {
                                        {register_empty("No strengths recorded", "The match analysis returned no candidate evidence rows.")}
                                    } else {
                                        div {
                                            class: "data-table-scroll",
                                            role: "region",
                                            "aria-label": "Match strengths table",
                                            tabindex: "0",
                                            table { class: "data-table",
                                                caption { "Candidate evidence mapped to role requirements" }
                                                thead {
                                                    tr {
                                                        th { scope: "col", "Skill" }
                                                        th { scope: "col", "Candidate evidence" }
                                                        th { scope: "col", "Relevance" }
                                                    }
                                                }
                                                tbody {
                                                    for (index, strength) in analysis.strengths.iter().enumerate() {
                                                        tr { key: "{index}",
                                                            td { strong { "{strength.skill}" } }
                                                            td { "{strength.evidence_quote}" }
                                                            td { class: "mono-cell", "{strength.relevance}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }

                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Requirement gap register" }
                                            h3 { class: "register-title", "Gaps" }
                                        }
                                        span { class: "classification classification-gap", "Gap" }
                                    }
                                    if analysis.gaps.is_empty() {
                                        {register_empty("No gaps recorded", "The match analysis returned no requirement gaps.")}
                                    } else {
                                        div {
                                            class: "data-table-scroll",
                                            role: "region",
                                            "aria-label": "Match gaps table",
                                            tabindex: "0",
                                            table { class: "data-table",
                                                caption { "Role requirements not yet supported by candidate evidence" }
                                                thead {
                                                    tr {
                                                        th { scope: "col", "Gap" }
                                                        th { scope: "col", "Role requirement" }
                                                        th { scope: "col", "Priority" }
                                                        th { scope: "col", "Recommended focus" }
                                                    }
                                                }
                                                tbody {
                                                    for (index, gap) in analysis.gaps.iter().enumerate() {
                                                        tr { key: "{index}",
                                                            td { strong { "{gap.skill}" } }
                                                            td { "{gap.requirement_quote}" }
                                                            td { class: "mono-cell", "{gap.importance}" }
                                                            td { "{gap.recommended_focus}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }

                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Caveats" }
                                            h3 { class: "register-title", "Risks" }
                                        }
                                        span { class: "classification classification-risk", "Risk" }
                                    }
                                    if analysis.risks.is_empty() {
                                        {register_empty("No risks recorded", "The match analysis returned no risk notes.")}
                                    } else {
                                        ul { class: "plain-list",
                                            for (index, risk) in analysis.risks.iter().enumerate() {
                                                li { key: "{index}", "{risk}" }
                                            }
                                        }
                                    }
                                }

                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Candidate wording" }
                                            h3 { class: "register-title", "Wording improvements" }
                                        }
                                    }
                                    if analysis.wording_improvements.is_empty() {
                                        {register_empty("No wording changes recorded", "The match analysis returned no résumé wording suggestions.")}
                                    } else {
                                        div {
                                            class: "data-table-scroll",
                                            role: "region",
                                            "aria-label": "Wording improvements table",
                                            tabindex: "0",
                                            table { class: "data-table",
                                                caption { "Suggested résumé wording changes with rationale" }
                                                thead {
                                                    tr {
                                                        th { scope: "col", "Original wording" }
                                                        th { scope: "col", "Suggested revision" }
                                                        th { scope: "col", "Rationale" }
                                                    }
                                                }
                                                tbody {
                                                    for (index, wording) in analysis.wording_improvements.iter().enumerate() {
                                                        tr { key: "{index}",
                                                            td { "{wording.original_text}" }
                                                            td { "{wording.suggested_revision}" }
                                                            td { class: "mono-cell", "{wording.rationale}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        } else {
                            {register_loading("Loading match ledger")}
                        }
                    }
                }

                if cur_tab == "company" {
                    section {
                        class: "detail-panel",
                        role: "tabpanel",
                        id: "{test_ids::DETAIL_TAB_COMPANY}_panel",
                        "aria-labelledby": "{test_ids::DETAIL_TAB_COMPANY}",
                        tabindex: "0",
                        if let Some(error) = company_error.read().as_ref() {
                            {register_error(
                                "Could not load the company dossier",
                                error.clone(),
                                load_company,
                            )}
                        } else if let Some(dossier) = company_data.read().as_ref() {
                            div { class: "register-stack",
                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Sourced research" }
                                            h2 { class: "register-title", "{dossier.company_name}" }
                                            p { class: "register-copy", "Company dossier for workspace {dossier.workspace_id}" }
                                        }
                                    }
                                    if let Some(overview) = dossier
                                        .overview
                                        .as_ref()
                                        .and_then(|value| value.as_ref())
                                    {
                                        p {
                                            id: "{test_ids::COMPANY_SUMMARY_LABEL}",
                                            "data-testid": "{test_ids::COMPANY_SUMMARY_LABEL}",
                                            class: "register-prose",
                                            "{overview}"
                                        }
                                    } else if let Some(summary) = dossier
                                        .summary
                                        .as_ref()
                                        .and_then(|value| value.as_ref())
                                    {
                                        p {
                                            id: "{test_ids::COMPANY_SUMMARY_LABEL}",
                                            "data-testid": "{test_ids::COMPANY_SUMMARY_LABEL}",
                                            class: "register-prose",
                                            "{summary}"
                                        }
                                    } else {
                                        div {
                                            id: "{test_ids::COMPANY_SUMMARY_LABEL}",
                                            "data-testid": "{test_ids::COMPANY_SUMMARY_LABEL}",
                                            {register_empty("No company overview returned", "The dossier has no overview or summary for this workspace.")}
                                        }
                                    }
                                    if let Some(business_model) = dossier
                                        .business_model
                                        .as_ref()
                                        .and_then(|value| value.as_ref())
                                    {
                                        p { class: "register-copy", "Business model: {business_model}" }
                                    }
                                }

                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Technology register" }
                                            h3 { class: "register-title", "Technology stack" }
                                        }
                                    }
                                    if let Some(tech_stack) = dossier
                                        .tech_stack
                                        .as_ref()
                                        .and_then(|value| value.as_ref())
                                    {
                                        if tech_stack.is_empty() {
                                            {register_empty("No technology entries", "The dossier returned an empty technology stack.")}
                                        } else {
                                            div {
                                                class: "data-table-scroll",
                                                role: "region",
                                                "aria-label": "Company technology stack table",
                                                tabindex: "0",
                                                table {
                                                    id: "{test_ids::COMPANY_TECH_STACK}",
                                                    "data-testid": "{test_ids::COMPANY_TECH_STACK}",
                                                    class: "data-table",
                                                    caption { "Technologies recorded in the company dossier" }
                                                    thead {
                                                        tr {
                                                            th { scope: "col", "Technology" }
                                                            th { scope: "col", "Category" }
                                                            th { scope: "col", "Verification" }
                                                            th { scope: "col", "Evidence refs" }
                                                        }
                                                    }
                                                    tbody {
                                                        for (index, item) in tech_stack.iter().enumerate() {
                                                            tr { key: "{index}",
                                                                td { strong { "{item.name}" } }
                                                                td { class: "mono-cell", "{item.category}" }
                                                                td {
                                                                    if item.verified.flatten().unwrap_or(false) {
                                                                        span { class: "badge badge-success", "Verified" }
                                                                    } else {
                                                                        span { class: "badge badge-neutral", "Unverified" }
                                                                    }
                                                                }
                                                                td { class: "mono-cell", "{evidence_ids_text(&item.evidence_ids)}" }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    } else {
                                        {register_empty("No technology entries", "The dossier did not include a technology stack.")}
                                    }
                                }

                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Chapter register" }
                                            h3 { class: "register-title", "Research chapters" }
                                        }
                                    }
                                    if let Some(chapters) = dossier
                                        .chapters
                                        .as_ref()
                                        .and_then(|value| value.as_ref())
                                    {
                                        if chapters.is_empty() {
                                            {register_empty("No research chapters", "The dossier returned no chapter records.")}
                                        } else {
                                            div { class: "register-list",
                                                for (index, chapter) in chapters.iter().enumerate() {
                                                    article { key: "{index}", class: "register-entry",
                                                        div { class: "register-entry-head",
                                                            h4 { class: "register-entry-title", "{chapter.title}" }
                                                            span { class: "mono-cell", "Refs {evidence_ids_text(&chapter.evidence_ids)}" }
                                                        }
                                                        p { class: "register-entry-copy", "{chapter.summary}" }
                                                        details { class: "notebook-details",
                                                            summary { "Chapter notes" }
                                                            pre { class: "notebook-pre", "{chapter.content_markdown}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    } else {
                                        {register_empty("No research chapters", "The dossier did not include chapter records.")}
                                    }
                                }

                                div { class: "register-section",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Supporting notes" }
                                            h3 { class: "register-title", "Engineering and interview context" }
                                        }
                                    }
                                    div { class: "register-notes",
                                        if let Some(notes) = dossier
                                            .architecture_notes
                                            .as_ref()
                                            .and_then(|value| value.as_ref())
                                        {
                                            if !notes.is_empty() {
                                                div { class: "register-note-group",
                                                    h4 { class: "register-note-title", "Architecture notes" }
                                                    ul { class: "plain-list",
                                                        for (index, note) in notes.iter().enumerate() {
                                                            li { key: "{index}", "{note}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                        if let Some(culture) = dossier
                                            .engineering_culture
                                            .as_ref()
                                            .and_then(|value| value.as_ref())
                                        {
                                            if !culture.is_empty() {
                                                div { class: "register-note-group",
                                                    h4 { class: "register-note-title", "Engineering culture" }
                                                    ul { class: "plain-list",
                                                        for (index, note) in culture.iter().enumerate() {
                                                            li { key: "{index}", "{note}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                        if let Some(notes) = dossier
                                            .interview_process_notes
                                            .as_ref()
                                            .and_then(|value| value.as_ref())
                                        {
                                            if !notes.is_empty() {
                                                div { class: "register-note-group",
                                                    h4 { class: "register-note-title", "Interview process" }
                                                    ul { class: "plain-list",
                                                        for (index, note) in notes.iter().enumerate() {
                                                            li { key: "{index}", "{note}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                        if let Some(notes) = dossier
                                            .operational_realities
                                            .as_ref()
                                            .and_then(|value| value.as_ref())
                                        {
                                            if !notes.is_empty() {
                                                div { class: "register-note-group",
                                                    h4 { class: "register-note-title", "Operational realities" }
                                                    ul { class: "plain-list",
                                                        for (index, note) in notes.iter().enumerate() {
                                                            li { key: "{index}", "{note}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                    div {
                                        id: "{test_ids::COMPANY_CITATIONS_LIST}",
                                        "data-testid": "{test_ids::COMPANY_CITATIONS_LIST}",
                                        class: "register-copy",
                                        style: "margin-top: 12px;",
                                        "Source references are shown as evidence IDs beside each technology and chapter. The dossier payload does not include source URLs."
                                    }
                                }
                            }
                        } else {
                            {register_loading("Loading company dossier")}
                        }
                    }
                }

                if cur_tab == "learning" {
                    section {
                        class: "detail-panel",
                        role: "tabpanel",
                        id: "{test_ids::DETAIL_TAB_LEARNING}_panel",
                        "aria-labelledby": "{test_ids::DETAIL_TAB_LEARNING}",
                        tabindex: "0",
                        if let Some(error) = learning_error.read().as_ref() {
                            {register_error(
                                "Could not load the learning register",
                                error.clone(),
                                load_learning,
                            )}
                        } else if let Some(units) = learning_data.read().as_ref() {
                            if units.is_empty() {
                                {register_empty("No learning units yet", "The learning plan has not produced lessons for this workspace.")}
                            } else {
                                div { class: "register-stack",
                                    div { class: "register-heading",
                                        div {
                                            p { class: "eyebrow", "Preparation register" }
                                            h2 { class: "register-title", "Learning plan" }
                                            p { class: "register-copy", "{learning_completed} of {learning_total} lessons marked complete. Completion is stored per lesson." }
                                        }
                                    }
                                    div {
                                        class: "data-table-scroll",
                                        role: "region",
                                        "aria-label": "Learning plan table",
                                        tabindex: "0",
                                        table {
                                            id: "{test_ids::LEARNING_LESSON_LIST}",
                                            "data-testid": "{test_ids::LEARNING_LESSON_LIST}",
                                            class: "data-table",
                                            caption { "Lessons, skills, and completion state" }
                                            thead {
                                                tr {
                                                    th { scope: "col", "Lesson" }
                                                    th { scope: "col", "Skill" }
                                                    th { scope: "col", "Estimate" }
                                                    th { scope: "col", "Prerequisites" }
                                                    th { scope: "col", "State" }
                                                }
                                            }
                                            tbody {
                                                for unit in units {
                                                    tr { key: "{unit.id}",
                                                        td {
                                                            strong { style: "display: block;", "{unit.title}" }
                                                            span { class: "register-entry-copy", "{unit.summary}" }
                                                        }
                                                        td { class: "mono-cell", "{unit.skill}" }
                                                        td { class: "num mono-cell", "{unit.estimated_minutes} min" }
                                                        td { class: "num mono-cell", "{unit.prerequisites.len()}" }
                                                        td {
                                                            div { class: "learning-state",
                                                                if unit.completed.unwrap_or(false) {
                                                                    span { class: "badge badge-success", "Completed" }
                                                                } else {
                                                                    span { class: "badge badge-neutral", "Not started" }
                                                                }
                                                                button {
                                                                    class: if unit.completed.unwrap_or(false) { "secondary button-compact" } else { "primary button-compact" },
                                                                    id: "{test_ids::LEARNING_TOGGLE_PREFIX}{unit.id}",
                                                                    "data-testid": "{test_ids::LEARNING_TOGGLE_PREFIX}{unit.id}",
                                                                    "aria-pressed": if unit.completed.unwrap_or(false) { "true" } else { "false" },
                                                                    disabled: toggling_lesson.read().is_some(),
                                                                    onclick: {
                                                                        let mut toggle_fn = handle_toggle_lesson.clone();
                                                                        let unit_id = unit.id.clone();
                                                                        move |_| toggle_fn(unit_id.clone())
                                                                    },
                                                                    if toggling_lesson.read().as_deref() == Some(unit.id.as_str()) {
                                                                        "Saving…"
                                                                    } else if unit.completed.unwrap_or(false) {
                                                                        "Mark not done"
                                                                    } else {
                                                                        "Mark done"
                                                                    }
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        } else {
                            {register_loading("Loading learning register")}
                        }
                    }
                }

                if cur_tab == "questions" {
                    section {
                        class: "detail-panel",
                        role: "tabpanel",
                        id: "{test_ids::DETAIL_TAB_QUESTIONS}_panel",
                        "aria-labelledby": "{test_ids::DETAIL_TAB_QUESTIONS}",
                        tabindex: "0",
                        div { class: "filter-bar",
                            div { class: "filter-group",
                                label { class: "dim-label", r#for: "{test_ids::QUESTIONS_FILTER_COMBO}", "Filter by difficulty" }
                                select {
                                    id: "{test_ids::QUESTIONS_FILTER_COMBO}",
                                    "data-testid": "{test_ids::QUESTIONS_FILTER_COMBO}",
                                    style: "max-width: 180px;",
                                    value: "{questions_difficulty}",
                                    onchange: move |evt| questions_difficulty.set(evt.value().clone()),
                                    option { value: "all", "All Difficulties" }
                                    option { value: "beginner", "Beginner" }
                                    option { value: "intermediate", "Intermediate" }
                                    option { value: "advanced", "Advanced" }
                                }
                            }
                            if questions_loaded {
                                span { class: "list-count", "{filtered_questions.len()} of {question_total} questions" }
                            }
                        }

                        if let Some(error) = questions_error.read().as_ref() {
                            {register_error(
                                "Could not load the question book",
                                error.clone(),
                                load_questions,
                            )}
                        } else if questions_data.read().is_some() {
                            if filtered_questions.is_empty() {
                                {register_empty("No questions match this filter", "Change the difficulty filter to inspect the rest of the question book.")}
                            } else {
                                div { class: "register-stack",
                                    for (index, question) in filtered_questions.iter().enumerate() {
                                        article { key: "{index}", class: "register-entry",
                                            div { class: "register-entry-head",
                                                div {
                                                    p { class: "eyebrow", "{category_label(question.category)} · {difficulty_presentation(question.difficulty).0}" }
                                                    h3 { class: "register-entry-title", "{question.question}" }
                                                }
                                                span {
                                                    class: "{difficulty_presentation(question.difficulty).1}",
                                                    "{difficulty_presentation(question.difficulty).0}"
                                                }
                                            }
                                            div { class: "chip-list",
                                                for skill in &question.skills_tested {
                                                    span { class: "chip", "{skill}" }
                                                }
                                            }
                                            p { class: "register-entry-copy", "Interviewer intent: {question.interviewer_intent}" }
                                            details { class: "notebook-details",
                                                summary { "Answer outline ({question.answer_outline.len()} steps)" }
                                                ul { class: "plain-list",
                                                    for (step_index, step) in question.answer_outline.iter().enumerate() {
                                                        li { key: "{step_index}", "{step}" }
                                                    }
                                                }
                                            }
                                            details { class: "notebook-details",
                                                summary { "Weak spots and follow-ups" }
                                                if !question.common_weaknesses.is_empty() {
                                                    h4 { class: "register-note-title", "Common weaknesses" }
                                                    ul { class: "plain-list",
                                                        for (weak_index, weakness) in question.common_weaknesses.iter().enumerate() {
                                                            li { key: "{weak_index}", "{weakness}" }
                                                        }
                                                    }
                                                }
                                                if !question.follow_up_questions.is_empty() {
                                                    h4 { class: "register-note-title", "Follow-up questions" }
                                                    ul { class: "plain-list",
                                                        for (follow_index, follow_up) in question.follow_up_questions.iter().enumerate() {
                                                            li { key: "{follow_index}", "{follow_up}" }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        } else {
                            {register_loading("Loading question book")}
                        }
                    }
                }
            }
        }
    }
}
