use crate::services::{
    api::ApiService,
    endpoint_config::{set_persisted_server_url, validate_and_normalize_url},
};
use crate::ui::test_ids::test_ids;
use dioxus::prelude::*;

#[derive(Props, Clone, PartialEq)]
pub struct ServerSetupProps {
    pub api: ApiService,
    pub current_url: Option<String>,
    pub on_saved: EventHandler<String>,
    pub on_cancel: Option<EventHandler<()>>,
}

#[component]
pub fn ServerSetupView(props: ServerSetupProps) -> Element {
    let mut url_text = use_signal(|| props.current_url.clone().unwrap_or_default());
    let mut error_msg = use_signal(|| Option::<String>::None);
    let mut is_submitting = use_signal(|| false);

    let handle_submit = {
        let mut is_submitting = is_submitting;
        move |evt: FormEvent| {
            evt.prevent_default();
            if *is_submitting.read() {
                return;
            }
            let input = url_text.read().clone();
            match validate_and_normalize_url(&input) {
                Err(e) => {
                    error_msg.set(Some(e.to_string()));
                }
                Ok(normalized) => {
                    error_msg.set(None);
                    is_submitting.set(true);
                    let api = props.api.clone();
                    let on_saved = props.on_saved;
                    spawn(async move {
                        if let Err(e) = api.set_base_url(normalized.clone()).await {
                            error_msg.set(Some(e.to_string()));
                            is_submitting.set(false);
                            return;
                        }
                        if let Err(e) = set_persisted_server_url(&normalized) {
                            error_msg.set(Some(e.to_string()));
                            is_submitting.set(false);
                            return;
                        }
                        is_submitting.set(false);
                        on_saved.call(normalized);
                    });
                }
            }
        }
    };

    let is_busy = *is_submitting.read();

    rsx! {
        main {
            class: "center-container",
            id: "{test_ids::SERVER_SETUP_SCREEN}",
            "data-testid": "{test_ids::SERVER_SETUP_SCREEN}",
            "aria-busy": if is_busy { "true" } else { "false" },
            section {
                class: "card",
                style: "box-shadow: none; max-width: 520px;",
                "aria-labelledby": "server-setup-title",
                p { class: "eyebrow", "Field notebook · server connection" }
                h1 {
                    id: "server-setup-title",
                    class: "title-1",
                    style: "margin-top: 2px;",
                    "Connect to Mensetsu Server"
                }
                p {
                    class: "dim-label",
                    style: "margin-top: 6px; margin-bottom: 20px;",
                    "Enter the base URL for your self-hosted Mensetsu API. Use http://127.0.0.1:3000 for local development."
                }

                if let Some(err) = error_msg.read().as_ref() {
                    div {
                        class: "error-banner",
                        role: "alert",
                        "aria-live": "assertive",
                        id: "{test_ids::SERVER_URL_ERROR_MESSAGE}",
                        "data-testid": "{test_ids::SERVER_URL_ERROR_MESSAGE}",
                        "{err}"
                    }
                }

                form {
                    onsubmit: handle_submit,
                    "aria-busy": if is_busy { "true" } else { "false" },
                    div { class: "register-section", style: "padding-top: 16px;",
                        label {
                            class: "field-label",
                            r#for: "{test_ids::INPUT_SERVER_URL}",
                            "API base URL"
                        }
                        input {
                            id: "{test_ids::INPUT_SERVER_URL}",
                            "data-testid": "{test_ids::INPUT_SERVER_URL}",
                            r#type: "url",
                            autocomplete: "url",
                            inputmode: "url",
                            autofocus: true,
                            disabled: is_busy,
                            "aria-required": "true",
                            "aria-describedby": "server-setup-help",
                            placeholder: "https://api.example.com",
                            value: "{url_text}",
                            oninput: move |evt| url_text.set(evt.value().clone()),
                        }
                        p { id: "server-setup-help", class: "field-help", "The URL is checked when you connect. Nothing is saved until the connection succeeds." }

                        if is_busy {
                            p { class: "field-help", role: "status", "aria-live": "polite", "Contacting the server and saving this address…" }
                        }
                    }

                    div { style: "display: flex; gap: 12px; justify-content: flex-end; margin-top: 24px;",
                        if let Some(on_cancel) = props.on_cancel {
                            button {
                                r#type: "button",
                                class: "secondary",
                                disabled: is_busy,
                                onclick: move |_| on_cancel.call(()),
                                "Cancel"
                            }
                        }
                        button {
                            r#type: "submit",
                            class: "primary",
                            id: "{test_ids::BUTTON_SAVE_SERVER_URL}",
                            "data-testid": "{test_ids::BUTTON_SAVE_SERVER_URL}",
                            disabled: is_busy,
                            if is_busy { "Connecting…" } else { "Connect" }
                        }
                    }
                }
            }
        }
    }
}
