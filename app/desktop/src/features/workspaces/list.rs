use super::{
    focus_by_id, format_timestamp, phase_label, status_presentation, status_progress_class,
};
use crate::services::api::ApiService;
use crate::ui::test_ids::test_ids;
use dioxus::prelude::*;
use mensetsu_contracts::models::{WorkspaceResponseDto, WorkspaceStatus};
use std::path::PathBuf;

#[derive(Props, Clone, PartialEq)]
pub struct WorkspaceListProps {
    pub api: ApiService,
    pub on_select_workspace: EventHandler<(String, String)>,
    pub on_settings: EventHandler<()>,
    pub on_logout: EventHandler<()>,
}

#[component]
pub fn WorkspaceListView(props: WorkspaceListProps) -> Element {
    let mut workspaces = use_signal(Vec::<WorkspaceResponseDto>::new);
    let mut filter = use_signal(|| "all".to_string());
    let mut error_msg = use_signal(|| Option::<String>::None);
    let mut is_loading = use_signal(|| true);
    let mut has_loaded = use_signal(|| false);
    let mut is_logging_out = use_signal(|| false);
    let mut show_create_dialog = use_signal(|| false);

    let mut create_company = use_signal(String::new);
    let mut create_role = use_signal(String::new);
    let mut create_resume_text = use_signal(String::new);
    let mut create_jd = use_signal(String::new);
    let mut selected_pdf_path = use_signal(|| Option::<PathBuf>::None);
    let mut create_error = use_signal(|| Option::<String>::None);
    let mut is_creating = use_signal(|| false);

    let api = props.api.clone();
    let on_settings = props.on_settings;
    let on_logout = props.on_logout;
    let on_select_workspace = props.on_select_workspace;

    let load_workspaces = {
        let api = api.clone();
        Callback::new(move |()| {
            is_loading.set(true);
            error_msg.set(None);
            let api = api.clone();
            spawn(async move {
                match api.list_workspaces().await {
                    Ok(list) => {
                        workspaces.set(list);
                        has_loaded.set(true);
                    }
                    Err(e) => {
                        error_msg.set(Some(e.to_string()));
                    }
                }
                is_loading.set(false);
            });
        })
    };

    use_effect(move || {
        load_workspaces.call(());
    });

    let handle_create_workspace = {
        let api = api.clone();
        let load_fn = load_workspaces;
        move |evt: FormEvent| {
            evt.prevent_default();
            if *is_creating.read() {
                return;
            }
            let company = create_company.read().trim().to_string();
            let role = create_role.read().trim().to_string();
            let jd = create_jd.read().trim().to_string();
            let resume = create_resume_text.read().trim().to_string();
            let pdf_opt = selected_pdf_path.read().clone();

            if company.is_empty() {
                create_error.set(Some("Company name is required".to_string()));
                return;
            }
            if role.is_empty() {
                create_error.set(Some("Role title is required".to_string()));
                return;
            }
            if jd.is_empty() {
                create_error.set(Some("Job description is required".to_string()));
                return;
            }
            if resume.is_empty() && pdf_opt.is_none() {
                create_error.set(Some(
                    "Either resume text or a PDF resume file is required".to_string(),
                ));
                return;
            }

            create_error.set(None);
            is_creating.set(true);
            let api = api.clone();
            let load_fn = load_fn;
            spawn(async move {
                let res = if let Some(pdf_path) = pdf_opt {
                    api.create_workspace_with_pdf(&company, &role, &jd, &pdf_path)
                        .await
                } else {
                    api.create_workspace(&company, &role, &resume, &jd).await
                };

                is_creating.set(false);
                match res {
                    Ok(_) => {
                        show_create_dialog.set(false);
                        focus_by_id(test_ids::NEW_WORKSPACE_BUTTON);
                        create_company.set(String::new());
                        create_role.set(String::new());
                        create_resume_text.set(String::new());
                        create_jd.set(String::new());
                        selected_pdf_path.set(None);
                        load_fn.call(());
                    }
                    Err(e) => {
                        create_error.set(Some(e.to_string()));
                    }
                }
            });
        }
    };

    let handle_pick_pdf = move |_| {
        let file = rfd::FileDialog::new()
            .add_filter("PDF files", &["pdf"])
            .pick_file();
        if let Some(path) = file {
            selected_pdf_path.set(Some(path));
            create_error.set(None);
        }
    };

    let cur_filter = filter.read().clone();
    let (total_count, ready_count, processing_count, filtered_items) = {
        let all = workspaces.read();
        let ready_count = all
            .iter()
            .filter(|ws| ws.status == WorkspaceStatus::Ready)
            .count();
        let processing_count = all
            .iter()
            .filter(|ws| ws.status == WorkspaceStatus::Processing)
            .count();
        let filtered = all
            .iter()
            .filter(|ws| match cur_filter.as_str() {
                "ready" => ws.status == WorkspaceStatus::Ready,
                "processing" => ws.status == WorkspaceStatus::Processing,
                _ => true,
            })
            .cloned()
            .collect::<Vec<_>>();
        (all.len(), ready_count, processing_count, filtered)
    };

    let close_create_dialog = Callback::new(move |()| {
        show_create_dialog.set(false);
        focus_by_id(test_ids::NEW_WORKSPACE_BUTTON);
    });

    rsx! {
        div {
            class: "app-layout",
            id: "{test_ids::MAIN_VIEW}",
            "data-testid": "{test_ids::MAIN_VIEW}",

            header { class: "app-header",
                div { class: "app-header-titles",
                    p { class: "eyebrow", "Field notebook · workspace index" }
                    h1 { class: "title-2", "Workspaces" }
                    p { class: "dim-label", "Role-fit ledgers you are preparing for" }
                }
                div { class: "app-header-actions",
                    button {
                        class: "primary",
                        id: "{test_ids::NEW_WORKSPACE_BUTTON}",
                        "data-testid": "{test_ids::NEW_WORKSPACE_BUTTON}",
                        onclick: move |_| show_create_dialog.set(true),
                        "+ New Workspace"
                    }
                    button {
                        class: "secondary",
                        id: "{test_ids::REFRESH_WORKSPACES_BUTTON}",
                        "data-testid": "{test_ids::REFRESH_WORKSPACES_BUTTON}",
                        disabled: *is_loading.read(),
                        onclick: move |_| load_workspaces.call(()),
                        if *is_loading.read() && *has_loaded.read() { "Refreshing…" } else { "Refresh" }
                    }
                    button {
                        class: "secondary",
                        id: "{test_ids::SETTINGS_BUTTON}",
                        "data-testid": "{test_ids::SETTINGS_BUTTON}",
                        onclick: move |_| on_settings.call(()),
                        "Settings"
                    }
                    button {
                        class: "secondary",
                        id: "{test_ids::LOGOUT_BUTTON}",
                        "data-testid": "{test_ids::LOGOUT_BUTTON}",
                        disabled: *is_logging_out.read(),
                        onclick: {
                            let api = api.clone();
                            move |_| {
                                if *is_logging_out.read() {
                                    return;
                                }
                                is_logging_out.set(true);
                                let api = api.clone();
                                spawn(async move {
                                    let _ = api.logout().await;
                                    on_logout.call(());
                                });
                            }
                        },
                        if *is_logging_out.read() { "Signing out…" } else { "Log out" }
                    }
                }
            }


            main { class: "app-content", "aria-busy": if *is_loading.read() { "true" } else { "false" },

                div { class: "filter-bar",
                    div { class: "filter-group", role: "group", "aria-label": "Filter workspaces",
                        button {
                            class: if cur_filter == "all" { "primary" } else { "secondary" },
                            id: "{test_ids::FILTER_ALL_BUTTON}",
                            "data-testid": "{test_ids::FILTER_ALL_BUTTON}",
                            "aria-pressed": if cur_filter == "all" { "true" } else { "false" },
                            onclick: move |_| filter.set("all".to_string()),
                            if *has_loaded.read() { "All ({total_count})" } else { "All" }
                        }
                        button {
                            class: if cur_filter == "ready" { "primary" } else { "secondary" },
                            id: "{test_ids::FILTER_READY_BUTTON}",
                            "data-testid": "{test_ids::FILTER_READY_BUTTON}",
                            "aria-pressed": if cur_filter == "ready" { "true" } else { "false" },
                            onclick: move |_| filter.set("ready".to_string()),
                            if *has_loaded.read() { "Ready ({ready_count})" } else { "Ready" }
                        }
                        button {
                            class: if cur_filter == "processing" { "primary" } else { "secondary" },
                            id: "{test_ids::FILTER_PROCESSING_BUTTON}",
                            "data-testid": "{test_ids::FILTER_PROCESSING_BUTTON}",
                            "aria-pressed": if cur_filter == "processing" { "true" } else { "false" },
                            onclick: move |_| filter.set("processing".to_string()),
                            if *has_loaded.read() { "Processing ({processing_count})" } else { "Processing" }
                        }
                    }
                    if *has_loaded.read() && total_count > 0 {
                        span { class: "list-count",
                            "{filtered_items.len()} of {total_count} "
                            if total_count == 1 { "workspace" } else { "workspaces" }
                        }
                    }
                }

                if let Some(err) = error_msg.read().as_ref() {
                    div { class: "error-banner", role: "alert", "aria-live": "assertive",
                        strong {
                            style: "display: block; margin-bottom: 2px;",
                            if *has_loaded.read() { "Could not refresh workspaces" } else { "Could not load workspaces" }
                        }
                        div { "{err}" }
                        button {
                            class: "secondary button-compact",
                            style: "margin-top: 8px;",
                            onclick: move |_| load_workspaces.call(()),
                            "Try again"
                        }
                    }
                }

                if *is_loading.read() && !*has_loaded.read() {
                    div {
                        class: "list-box",
                        role: "status",
                        "aria-label": "Loading workspaces",
                        for _ in 0..3 {
                            div { class: "list-item skeleton-list-item", "aria-hidden": "true",
                                div { class: "workspace-item-main",
                                    div { class: "skeleton skeleton-line", style: "width: 52%;" }
                                    div { class: "skeleton skeleton-line", style: "width: 34%;" }
                                }
                                div { class: "skeleton skeleton-badge" }
                            }
                        }
                        span { class: "visually-hidden", "Loading workspaces…" }
                    }
                } else if *has_loaded.read() {
                    if total_count == 0 {
                        div { class: "empty-state-panel",
                            h2 { class: "empty-state-title", "No workspaces yet" }
                            p { class: "dim-label", style: "margin-bottom: 16px;", "Create a workspace to analyze a role, research the company, and build a practice plan." }
                            button {
                                class: "primary",
                                onclick: move |_| show_create_dialog.set(true),
                                "Create your first workspace"
                            }
                        }
                    } else if filtered_items.is_empty() {
                        div { class: "empty-state-panel",
                            h2 { class: "empty-state-title", "No workspaces match this filter" }
                            p { class: "dim-label", style: "margin-bottom: 16px;", "Try a different status filter." }
                            button {
                                class: "secondary",
                                onclick: move |_| filter.set("all".to_string()),
                                "Show all workspaces"
                            }
                        }
                    } else {
                        div {
                            class: "list-box",
                            id: "{test_ids::WORKSPACE_LIST}",
                            "data-testid": "{test_ids::WORKSPACE_LIST}",
                            for ws in filtered_items {
                                {
                                    let ws_id = ws.id.clone();
                                    let title = format!("{} — {}", ws.company_name, ws.role_title);
                                    let item_test_id = format!("{}{}", test_ids::WORKSPACE_ITEM_PREFIX, ws.id);
                                    let (status_label, status_class) = status_presentation(ws.status);
                                    let progress_class = status_progress_class(ws.status);
                                    let progress = ws.progress_percent.clamp(0, 100);
                                    let phase = phase_label(ws.current_phase);
                                    let updated = format_timestamp(&ws.updated_at);
                                    let on_select = on_select_workspace;
                                    rsx! {
                                        button {
                                            r#type: "button",
                                            class: "list-item workspace-item",
                                            key: "{ws.id}",
                                            id: "{item_test_id}",
                                            "data-testid": "{item_test_id}",
                                            onclick: move |_| on_select.call((ws_id.clone(), title.clone())),
                                            span { class: "workspace-item-main",
                                                span { class: "workspace-item-title", "{ws.company_name} — {ws.role_title}" }
                                                span { class: "workspace-item-meta", "{phase} · updated {updated}" }
                                                span { class: "workspace-item-id", "ID {ws.id}" }
                                                span { class: "workspace-item-progress",
                                                    span {
                                                        class: "progress-track",
                                                        role: "progressbar",
                                                        "aria-label": "Preparation progress",
                                                        "aria-valuemin": "0",
                                                        "aria-valuemax": "100",
                                                        "aria-valuenow": "{progress}",
                                                        span { class: "{progress_class}", style: "width: {progress}%;" }
                                                    }
                                                    span { class: "progress-value mono", "{progress}%" }
                                                }
                                            }
                                            span { class: "workspace-item-side",
                                                span { class: "{status_class}", "{status_label}" }
                                                span { class: "workspace-item-chevron", "aria-hidden": "true", "→" }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }


            if *show_create_dialog.read() {
                div { class: "modal-backdrop",
                    div {
                        class: "modal",
                        role: "dialog",
                        "aria-modal": "true",
                        "aria-labelledby": "create-workspace-title",
                        "aria-describedby": "create-workspace-desc",
                        onkeydown: move |evt| {
                            if evt.key() == Key::Escape && !*is_creating.read() {
                                close_create_dialog.call(());
                            }
                        },

                        h2 {
                            id: "create-workspace-title",
                            class: "title-2",
                            style: "margin-bottom: 6px;",
                            "Start a workspace"
                        }
                        p {
                            id: "create-workspace-desc",
                            class: "dim-label",
                            style: "margin-bottom: 16px;",
                            "Add the role and candidate evidence. Analysis starts as soon as the record is created."
                        }

                        if let Some(err) = create_error.read().as_ref() {
                            div {
                                class: "error-banner",
                                role: "alert",
                                id: "{test_ids::CREATE_ERROR_LABEL}",
                                "data-testid": "{test_ids::CREATE_ERROR_LABEL}",
                                "{err}"
                            }
                        }

                        form {
                            onsubmit: handle_create_workspace,
                            "aria-busy": if *is_creating.read() { "true" } else { "false" },

                            div { style: "display: flex; flex-direction: column; gap: 12px; max-height: 65vh; overflow-y: auto; padding-right: 4px;",
                                div {
                                    label { class: "dim-label", style: "display: block; margin-bottom: 4px;", r#for: "{test_ids::CREATE_COMPANY_INPUT}", "Company Name" }
                                    input {
                                        id: "{test_ids::CREATE_COMPANY_INPUT}",
                                        "data-testid": "{test_ids::CREATE_COMPANY_INPUT}",
                                        autofocus: true,
                                        "aria-required": "true",
                                        placeholder: "e.g. Acme Corp",
                                        value: "{create_company}",
                                        oninput: move |evt| create_company.set(evt.value().clone()),
                                    }
                                }

                                div {
                                    label { class: "dim-label", style: "display: block; margin-bottom: 4px;", r#for: "{test_ids::CREATE_ROLE_INPUT}", "Role Title" }
                                    input {
                                        id: "{test_ids::CREATE_ROLE_INPUT}",
                                        "data-testid": "{test_ids::CREATE_ROLE_INPUT}",
                                        "aria-required": "true",
                                        placeholder: "e.g. Senior Software Engineer",
                                        value: "{create_role}",
                                        oninput: move |evt| create_role.set(evt.value().clone()),
                                    }
                                }

                                div {
                                    label { class: "dim-label", style: "display: block; margin-bottom: 4px;", r#for: "{test_ids::CREATE_JD_INPUT}", "Job Description" }
                                    textarea {
                                        id: "{test_ids::CREATE_JD_INPUT}",
                                        "data-testid": "{test_ids::CREATE_JD_INPUT}",
                                        "aria-required": "true",
                                        rows: "3",
                                        placeholder: "Paste the job description here...",
                                        value: "{create_jd}",
                                        oninput: move |evt| create_jd.set(evt.value().clone()),
                                    }
                                }

                                div {
                                    label { class: "dim-label", style: "display: block; margin-bottom: 4px;", r#for: "{test_ids::CREATE_RESUME_INPUT}", "Résumé (Text or PDF)" }
                                    textarea {
                                        id: "{test_ids::CREATE_RESUME_INPUT}",
                                        "data-testid": "{test_ids::CREATE_RESUME_INPUT}",
                                        "aria-describedby": "create-resume-help",
                                        rows: "3",
                                        placeholder: "Paste plain text résumé...",
                                        value: "{create_resume_text}",
                                        oninput: move |evt| create_resume_text.set(evt.value().clone()),
                                    }
                                    div { style: "display: flex; align-items: center; gap: 8px; margin-top: 6px;",
                                        button {
                                            r#type: "button",
                                            class: "secondary",
                                            id: "{test_ids::CREATE_PDF_BUTTON}",
                                            "data-testid": "{test_ids::CREATE_PDF_BUTTON}",
                                            style: "font-size: 12px; padding: 4px 8px;",
                                            onclick: handle_pick_pdf,
                                            "Select PDF File"
                                        }
                                        if let Some(path) = selected_pdf_path.read().as_ref() {
                                            span {
                                                id: "{test_ids::CREATE_PDF_LABEL}",
                                                "data-testid": "{test_ids::CREATE_PDF_LABEL}",
                                                class: "dim-label",
                                                "{path.file_name().and_then(|n| n.to_str()).unwrap_or(\"selected.pdf\")}"
                                            }
                                        }
                                    }
                                    p { id: "create-resume-help", class: "field-help", "Provide résumé text or choose a PDF file." }
                                }
                            }

                            div { style: "display: flex; justify-content: flex-end; gap: 12px; margin-top: 20px;",
                                button {
                                    r#type: "button",
                                    class: "secondary",
                                    id: "{test_ids::CREATE_CANCEL_BUTTON}",
                                    "data-testid": "{test_ids::CREATE_CANCEL_BUTTON}",
                                    onclick: move |_| close_create_dialog.call(()),
                                    "Cancel"
                                }
                                button {
                                    r#type: "submit",
                                    class: "primary",
                                    id: "{test_ids::CREATE_SUBMIT_BUTTON}",
                                    "data-testid": "{test_ids::CREATE_SUBMIT_BUTTON}",
                                    disabled: *is_creating.read(),
                                    if *is_creating.read() { "Creating..." } else { "Create" }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
