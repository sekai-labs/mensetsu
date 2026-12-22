use crate::services::api::{ApiError, ApiService};
use crate::ui::test_ids::test_ids;
use dioxus::prelude::*;

#[derive(Props, Clone, PartialEq)]
pub struct AuthProps {
    pub api: ApiService,
    pub on_success: EventHandler<()>,
    pub on_change_server: EventHandler<()>,
}

#[component]
pub fn AuthView(props: AuthProps) -> Element {
    let mut is_register_mode = use_signal(|| false);
    let mut name_text = use_signal(String::new);
    let mut email_text = use_signal(String::new);
    let mut password_text = use_signal(String::new);
    let mut two_fa_code = use_signal(String::new);
    let mut temp_2fa_token = use_signal(|| Option::<String>::None);
    let mut error_msg = use_signal(|| Option::<String>::None);
    let mut is_submitting = use_signal(|| false);
    let api = props.api.clone();
    let on_success = props.on_success;

    let handle_submit = {
        let api = api.clone();
        move |evt: FormEvent| {
            evt.prevent_default();
            if *is_submitting.read() {
                return;
            }
            error_msg.set(None);
            is_submitting.set(true);
            let api = api.clone();
            let is_reg = *is_register_mode.read();
            let email = email_text.read().clone();
            let password = password_text.read().clone();
            let name = name_text.read().clone();

            spawn(async move {
                let res = if is_reg {
                    api.register(&name, &email, &password).await
                } else {
                    api.login(&email, &password).await
                };

                is_submitting.set(false);
                match res {
                    Ok(_) => {
                        on_success.call(());
                    }
                    Err(ApiError::Requires2Fa { temp_token }) => {
                        temp_2fa_token.set(Some(temp_token));
                        two_fa_code.set(String::new());
                    }
                    Err(e) => {
                        error_msg.set(Some(e.to_string()));
                    }
                }
            });
        }
    };

    let handle_2fa_submit = {
        let api = api.clone();
        move |evt: FormEvent| {
            evt.prevent_default();
            if *is_submitting.read() {
                return;
            }
            if let Some(temp) = temp_2fa_token.read().clone() {
                error_msg.set(None);
                is_submitting.set(true);
                let api = api.clone();
                let code = two_fa_code.read().clone();

                spawn(async move {
                    let res = api.login_2fa(&temp, &code).await;
                    is_submitting.set(false);
                    match res {
                        Ok(_) => {
                            on_success.call(());
                        }
                        Err(e) => {
                            error_msg.set(Some(e.to_string()));
                        }
                    }
                });
            }
        }
    };

    let is_register = *is_register_mode.read();
    let is_busy = *is_submitting.read();
    let has_2fa = temp_2fa_token.read().is_some();

    rsx! {
        main {
            class: "center-container",
            id: "{test_ids::AUTH_VIEW}",
            "data-testid": "{test_ids::AUTH_VIEW}",
            "aria-busy": if is_busy { "true" } else { "false" },
            section {
                class: "card",
                style: "box-shadow: none; max-width: 460px;",
                "aria-labelledby": "auth-title",
                p { class: "eyebrow", "Field notebook · account access" }
                div { style: "display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 16px;",
                    div {
                        h1 { id: "auth-title", class: "title-1", "Welcome to Mensetsu" }
                        p { class: "dim-label", style: "margin-top: 4px;", "Evidence-backed interview preparation" }
                    }
                    button {
                        r#type: "button",
                        class: "secondary button-compact",
                        "aria-label": "Change server connection",
                        onclick: move |_| props.on_change_server.call(()),
                        "Server"
                    }
                }

                if let Some(err) = error_msg.read().as_ref() {
                    div {
                        class: "error-banner",
                        role: "alert",
                        "aria-live": "assertive",
                        id: "{test_ids::AUTH_ERROR_LABEL}",
                        "data-testid": "{test_ids::AUTH_ERROR_LABEL}",
                        "{err}"
                    }
                }

                div { class: "register-section", style: "padding-top: 16px;",
                    if !has_2fa {
                        div { style: "display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 14px;",
                            span { class: "eyebrow", if is_register { "New account" } else { "Existing account" } }
                            button {
                                r#type: "button",
                                class: "secondary button-compact",
                                id: "{test_ids::AUTH_MODE_SWITCH}",
                                "data-testid": "{test_ids::AUTH_MODE_SWITCH}",
                                "aria-pressed": if is_register { "true" } else { "false" },
                                disabled: is_busy,
                                onclick: move |_| {
                                    let cur = *is_register_mode.read();
                                    is_register_mode.set(!cur);
                                    error_msg.set(None);
                                },
                                if is_register {
                                    "Already have an account? Sign In"
                                } else {
                                    "Need an account? Register"
                                }
                            }
                        }

                        form {
                            onsubmit: handle_submit,
                            "aria-busy": if is_busy { "true" } else { "false" },
                            if is_register {
                                div { style: "margin-bottom: 12px;",
                                    label {
                                        class: "field-label",
                                        r#for: "{test_ids::AUTH_NAME_INPUT}",
                                        "Full name"
                                    }
                                    input {
                                        id: "{test_ids::AUTH_NAME_INPUT}",
                                        "data-testid": "{test_ids::AUTH_NAME_INPUT}",
                                        autocomplete: "name",
                                        autofocus: true,
                                        disabled: is_busy,
                                        "aria-required": "true",
                                        placeholder: "Full name",
                                        value: "{name_text}",
                                        oninput: move |evt| name_text.set(evt.value().clone()),
                                    }
                                }
                            }

                            div { style: "margin-bottom: 12px;",
                                label {
                                    class: "field-label",
                                    r#for: "{test_ids::AUTH_EMAIL_INPUT}",
                                    "Email address"
                                }
                                input {
                                    id: "{test_ids::AUTH_EMAIL_INPUT}",
                                    "data-testid": "{test_ids::AUTH_EMAIL_INPUT}",
                                    r#type: "email",
                                    autocomplete: "email",
                                    autofocus: !is_register,
                                    disabled: is_busy,
                                    "aria-required": "true",
                                    placeholder: "Email address",
                                    value: "{email_text}",
                                    oninput: move |evt| email_text.set(evt.value().clone()),
                                }
                            }

                            div { style: "margin-bottom: 20px;",
                                label {
                                    class: "field-label",
                                    r#for: "{test_ids::AUTH_PASSWORD_INPUT}",
                                    "Password"
                                }
                                input {
                                    id: "{test_ids::AUTH_PASSWORD_INPUT}",
                                    "data-testid": "{test_ids::AUTH_PASSWORD_INPUT}",
                                    r#type: "password",
                                    autocomplete: if is_register { "new-password" } else { "current-password" },
                                    disabled: is_busy,
                                    "aria-required": "true",
                                    placeholder: "Password",
                                    value: "{password_text}",
                                    oninput: move |evt| password_text.set(evt.value().clone()),
                                }
                            }

                            button {
                                r#type: "submit",
                                class: "primary",
                                id: "{test_ids::AUTH_SUBMIT_BUTTON}",
                                "data-testid": "{test_ids::AUTH_SUBMIT_BUTTON}",
                                style: "width: 100%;",
                                disabled: is_busy,
                                if is_busy {
                                    "Please wait…"
                                } else if is_register {
                                    "Create account"
                                } else {
                                    "Log in"
                                }
                            }
                        }
                    } else {
                        div { style: "margin-bottom: 14px;",
                            p { class: "eyebrow", "Second factor" }
                            p { class: "field-help", style: "margin-top: 4px;", "Enter the six-digit code from your authenticator app." }
                        }

                        form {
                            onsubmit: handle_2fa_submit,
                            "aria-busy": if is_busy { "true" } else { "false" },
                            div { style: "margin-bottom: 16px;",
                                label {
                                    class: "field-label",
                                    r#for: "{test_ids::AUTH_2FA_INPUT}",
                                    "Two-factor authentication code"
                                }
                                input {
                                    id: "{test_ids::AUTH_2FA_INPUT}",
                                    "data-testid": "{test_ids::AUTH_2FA_INPUT}",
                                    autocomplete: "one-time-code",
                                    inputmode: "numeric",
                                    autofocus: true,
                                    disabled: is_busy,
                                    "aria-required": "true",
                                    placeholder: "6-digit code",
                                    value: "{two_fa_code}",
                                    oninput: move |evt| two_fa_code.set(evt.value().clone()),
                                }
                            }

                            div { style: "display: flex; gap: 12px;",
                                button {
                                    r#type: "button",
                                    class: "secondary",
                                    style: "flex: 1;",
                                    disabled: is_busy,
                                    onclick: move |_| {
                                        temp_2fa_token.set(None);
                                        two_fa_code.set(String::new());
                                        error_msg.set(None);
                                    },
                                    "Cancel"
                                }
                                button {
                                    r#type: "submit",
                                    class: "primary",
                                    id: "{test_ids::AUTH_2FA_SUBMIT}",
                                    "data-testid": "{test_ids::AUTH_2FA_SUBMIT}",
                                    style: "flex: 2;",
                                    disabled: is_busy,
                                    if is_busy { "Verifying…" } else { "Submit code" }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
