export interface paths {
    "/api/v1/admin/analytics/tokens/daily": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns per-day token usage across all users over the last 30 days.
         * @description Requires authentication and re-checks the admin role from the database, returning
         *     403 for non-admins.
         *
         *     # Arguments
         *     * `state` - Application state providing the database.
         *     * `auth_user` - Authenticated caller whose admin role is verified.
         *
         *     # Returns
         *     Daily usage items plus platform-wide period totals.
         *
         *     # Errors
         *     Returns [`AppError::Forbidden`] for non-admins and [`AppError::Database`] on failures.
         */
        get: operations["admin_daily_token_usage"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/oauth/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists configured OAuth providers with secrets redacted.
         * @description Requires authentication and admin privileges via [`verify_admin`]; non-admins get 403.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `auth_user` - Authenticated caller whose admin role is verified.
         *
         *     # Returns
         *     Provider configurations safe to expose to admins.
         *
         *     # Errors
         *     Returns [`AppError::Forbidden`] for non-admins and propagates service failures.
         */
        get: operations["admin_list_providers"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/oauth/providers/{provider_key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Creates or updates an OAuth provider configuration.
         * @description Requires authentication and admin privileges. The provider key comes from the path;
         *     omitted fields in the payload preserve their stored values. Validation errors yield
         *     400 and non-admins 403.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `auth_user` - Authenticated caller whose admin role is verified.
         *     * `provider_key` - Provider key from the path.
         *     * `payload` - Provider configuration; omitted fields are preserved.
         *
         *     # Returns
         *     The saved provider configuration with secrets redacted.
         *
         *     # Errors
         *     Returns [`AppError`] for validation failures, forbidden callers, or service errors.
         */
        put: operations["admin_upsert_provider"];
        post?: never;
        /**
         * Deletes an OAuth provider configuration.
         * @description Requires authentication and admin privileges. Returns 204 on success, 403 for
         *     non-admins, and 404 when the provider does not exist.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `auth_user` - Authenticated caller whose admin role is verified.
         *     * `provider_key` - Provider key from the path.
         *
         *     # Returns
         *     `204 No Content` after deletion.
         *
         *     # Errors
         *     Returns [`AppError`] for forbidden callers, missing providers, or service failures.
         */
        delete: operations["admin_delete_provider"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/pipelines": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists workspace pipelines for administrators with search and cursor pagination.
         * @description Results are ordered by creation time descending. The cursor is bound to the admin scope and a
         *     fingerprint of the search term; a tampered or mismatched cursor is rejected. A one-row lookahead
         *     decides whether a next cursor is emitted, and matching execution records are joined by id.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and JWT signing secret.
         *     * `auth_user` - Authenticated user; must be an admin.
         *     * `query` - Page size, optional cursor, and optional search text.
         *
         *     # Returns
         *     The pipeline page, optional next cursor, and total matching count.
         *
         *     # Errors
         *     Returns `Forbidden` for non-admins, validation errors for bad limits/q/cursors, and database
         *     errors when queries fail or rows are missing required fields.
         */
        get: operations["list_pipelines"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/pipelines/{workspace_id}/logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns a workspace's pipeline logs in ascending time order with cursor pagination.
         * @description The cursor is bound to the admin scope and a fingerprint of the workspace id. A one-row
         *     lookahead produces the next cursor, and helper `cursor_*` fields are stripped from the output.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and JWT signing secret.
         *     * `auth_user` - Authenticated user; must be an admin.
         *     * `workspace_id` - Workspace whose logs are requested.
         *     * `query` - Page size and optional cursor.
         *
         *     # Returns
         *     The log page, optional next cursor, total count, and cleaned workspace id.
         *
         *     # Errors
         *     Returns `Forbidden` for non-admins, validation errors for bad limits/cursors, and database
         *     errors for failed queries or malformed rows.
         */
        get: operations["get_pipeline_logs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists configured platform LLM providers for administrators.
         * @description Encrypted keys are never returned; only a `has_key` flag indicates whether one is stored. When
         *     no providers are configured, a built-in default list (OpenAI, Anthropic, Gemini, OpenRouter,
         *     Ollama) is returned with keys disabled.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated user; must be an admin.
         *
         *     # Returns
         *     Provider descriptors safe for administrative display.
         *
         *     # Errors
         *     Returns `Forbidden` for non-admins and a database error when the provider query fails.
         */
        get: operations["list_admin_providers"];
        put?: never;
        /**
         * Creates or updates a platform LLM provider for administrators.
         * @description Fields absent from the payload inherit the existing record's values (or defaults). A supplied
         *     non-blank base URL is SSRF-validated, and a supplied non-blank API key is encrypted before
         *     storage; omitting the key preserves the existing one. The provider key is lowercased.
         *
         *     # Arguments
         *     * `state` - Application state providing the database, encryption service, and SSRF allowlist.
         *     * `auth_user` - Authenticated user; must be an admin.
         *     * `payload` - Provider key plus optional name, base URL, API key, enabled flag, and models.
         *
         *     # Returns
         *     `200 OK` after the upsert succeeds.
         *
         *     # Errors
         *     Returns `Forbidden` for non-admins, an SSRF/encryption error for unsafe inputs, and a database
         *     error when reading or writing the provider fails.
         */
        post: operations["upsert_admin_provider"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns all dynamic system configuration entries as a key/value object for administrators.
         * @description # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated user; must be an admin.
         *
         *     # Returns
         *     A JSON object mapping each `system_config` key to its stored value.
         *
         *     # Errors
         *     Returns `Forbidden` for non-admins and a database error when the config query fails.
         */
        get: operations["get_admin_settings"];
        /**
         * Upserts each key/value pair in the JSON payload into `system_config` for administrators.
         * @description Non-object payloads are accepted but perform no writes. Entries are written sequentially and
         *     marked non-secret with the acting admin as `updated_by`; the operation is not transactional.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated user; must be an admin and is recorded as the updater.
         *     * `payload` - JSON object of configuration keys to new values.
         *
         *     # Returns
         *     `200 OK` after processing all entries.
         *
         *     # Errors
         *     Returns `Forbidden` for non-admins and a database error for the first failed upsert, including
         *     the offending key.
         */
        put: operations["update_admin_settings"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/usage/tokens": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns paginated token-usage records across all users.
         * @description Requires authentication and re-checks the admin role from the database, returning
         *     403 for non-admins. Filter aliases and dates are resolved like the user endpoint,
         *     with an optional `user_id` filter; totals cover the platform scope.
         *
         *     # Arguments
         *     * `state` - Application state providing the database.
         *     * `auth_user` - Authenticated caller whose admin role is verified.
         *     * `query` - Pagination, search, and filter parameters.
         *
         *     # Returns
         *     A page of usage rows with platform-wide totals and the next cursor.
         *
         *     # Errors
         *     Returns [`AppError::Forbidden`] for non-admins, [`AppError::Validation`] for bad
         *     cursors/dates, and [`AppError::Database`] on query failures.
         */
        get: operations["admin_token_usage"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["list_admin_users"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/users/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch: operations["update_admin_user"];
        trace?: never;
    };
    "/api/v1/analytics/tokens/daily": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns per-day token usage for the authenticated user over the last 30 days.
         * @description Requires authentication. Items are ordered chronologically and include aggregate
         *     totals over the period.
         *
         *     # Arguments
         *     * `state` - Application state providing the database.
         *     * `auth_user` - Authenticated caller whose daily usage is returned.
         *
         *     # Returns
         *     Daily usage items plus period totals.
         *
         *     # Errors
         *     Returns [`AppError::Database`] on query failures or malformed aggregate rows.
         */
        get: operations["user_daily_token_usage"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/applications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the authenticated user's job applications with cursor pagination, optional text search,
         *     and an exact canonical-URL filter.
         * @description # Arguments
         *     * `state` — application state with the DB client and JWT secret.
         *     * `auth` — authenticated user; results are always scoped to this user.
         *     * `query` — `limit`, opaque `cursor`, free-text `q`, and optional `canonical_url`.
         *
         *     # Returns
         *     A page of application DTOs in descending creation order, the next cursor when more rows exist,
         *     and the total matching count.
         *
         *     # Errors
         *     Returns `400` validation errors for an invalid limit, filter, or cursor, and database errors
         *     when the page or count query fails.
         */
        get: operations["list_applications"];
        put?: never;
        /**
         * `POST /api/v1/applications` — prepares a new application for the authenticated user.
         * @description # Arguments
         *     * `State(s)` — application state with DB and identity services.
         *     * `a` — authenticated user; the application is owned by them.
         *     * `Json(p)` — job details, resume upload, and application method/email.
         *
         *     # Returns
         *     `201 Created` with the new application, or `200 OK` when an identical application already
         *     exists for the same canonical URL.
         *
         *     # Errors
         *     Returns `400` for invalid URL/text/email/upload input and `409` when a duplicate exists with
         *     different details or a guarded write loses a race.
         */
        post: operations["prepare_application"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/applications/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Fetches one application owned by the authenticated user.
         * @description # Arguments
         *     * `State(s)` — application state with the DB client.
         *     * `a` — authenticated user; access is restricted to their applications.
         *     * `Path(id)` — application record ID from the URL.
         *
         *     # Returns
         *     `200 OK` with the application DTO.
         *
         *     # Errors
         *     Returns `400` for a malformed ID, `404` when the application is absent or owned by someone
         *     else, and database errors on query failure.
         */
        get: operations["get_application"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/applications/{id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * `POST /api/v1/applications/{id}/approve` — approves a prepared application pinned to a
         *     revision.
         * @description # Arguments
         *     * `State(s)` — application state with the DB client.
         *     * `a` — authenticated owner.
         *     * `Path(id)` — application record ID.
         *     * `Json(p)` — `revision` the caller reviewed; must match the stored revision.
         *
         *     # Returns
         *     `200 OK` with the approved application.
         *
         *     # Errors
         *     Returns `404` when the application is missing or not owned by the user, `409` when the
         *     revision is stale, the resume is unavailable, or the status is not `prepared`.
         */
        post: operations["approve_application"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/applications/{id}/block": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * `POST /api/v1/applications/{id}/block` — moves a prepared or approved application to
         *     `needs_review` with a reason code.
         * @description # Arguments
         *     * `State(s)` — application state with the DB client.
         *     * `a` — authenticated owner.
         *     * `Path(id)` — application record ID.
         *     * `Json(p)` — `reason_code` describing why automation was blocked.
         *
         *     # Returns
         *     `200 OK` with the application in `needs_review`.
         *
         *     # Errors
         *     Returns `404` when the application is missing or not owned by the user and `409` when its
         *     status is not `prepared`/`approved` or the write loses a race.
         */
        post: operations["block_application"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/applications/{id}/prepare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * `PUT /api/v1/applications/{id}/prepare` — re-prepares an application currently needing review.
         * @description # Arguments
         *     * `State(s)` — application state with DB and identity services.
         *     * `a` — authenticated user; only their application can be updated.
         *     * `Path(id)` — application record ID from the URL.
         *     * `Json(p)` — replacement job details, resume upload, and method/email.
         *
         *     # Returns
         *     `200 OK` with the re-prepared application.
         *
         *     # Errors
         *     Returns `404` when the application is missing or not owned by the user, `409` when its status
         *     is not `needs_review` or a write conflicts, and `400` for invalid input.
         */
        put: operations["reprepare_application"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/applications/{id}/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * `POST /api/v1/applications/{id}/reconcile` — resolves an application whose submission outcome
         *     was uncertain.
         * @description When `submitted` is true, an `unknown` application is promoted to `submitted` (creating or
         *     recovering its workspace); an already submitted one only has its dispatch state verified.
         *     When false, an `unknown` application returns to `needs_review`.
         *
         *     # Arguments
         *     * `State(s)` — application state with DB and workspace services.
         *     * `a` — authenticated owner.
         *     * `Path(id)` — application record ID.
         *     * `Json(p)` — whether the submission is now confirmed.
         *
         *     # Returns
         *     `200 OK` with the reconciled application.
         *
         *     # Errors
         *     Returns `404` when not found or not owned and `409` when the status does not permit
         *     reconciliation or a guarded write races.
         */
        post: operations["reconcile_application"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/applications/{id}/result": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * `POST /api/v1/applications/{id}/result` — records the automation outcome for a submitting
         *     application and creates the workspace on confirmed submission.
         * @description Confirmed marks the application submitted (requiring a valid confirmation URL for web
         *     applications); uncertain marks it `unknown`; not submitted returns it to `needs_review`.
         *     Repeating `confirmed` on an already submitted application verifies and repairs dispatch
         *     state.
         *
         *     # Arguments
         *     * `State(s)` — application state with DB and workspace services.
         *     * `a` — authenticated owner.
         *     * `Path(id)` — application record ID.
         *     * `Json(p)` — outcome and optional confirmation URL.
         *
         *     # Returns
         *     `200 OK` with the application in its resulting status.
         *
         *     # Errors
         *     Returns `404` when not found or not owned, and `409` when the status does not permit recording,
         *     the confirmation URL is invalid, a submitted outcome cannot change, or a guarded write races.
         */
        post: operations["record_result"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/applications/{id}/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * `POST /api/v1/applications/{id}/start` — marks an approved application as submitting.
         * @description # Arguments
         *     * `State(s)` — application state with the DB client.
         *     * `a` — authenticated owner.
         *     * `Path(id)` — application record ID.
         *
         *     # Returns
         *     `200 OK` with the application in `submitting` status.
         *
         *     # Errors
         *     Returns `404` when the application is missing or not owned by the user, `409` when the resume
         *     is unavailable or the status is not `approved`.
         */
        post: operations["start_application"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/2fa/disable": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Verifies the current TOTP code and disables 2FA for the authenticated user.
         * @description # Arguments
         *     * `state` - Application state providing the identity service.
         *     * `auth_user` - Authenticated user disabling 2FA.
         *     * `payload` - TOTP code proving possession of the second factor.
         *
         *     # Returns
         *     JSON of the updated user with 2FA disabled.
         *
         *     # Errors
         *     Propagates an invalid-code error or identity-service failures.
         */
        post: operations["disable_2fa"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/2fa/setup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Begins TOTP enrollment for the authenticated user, returning the secret and provisioning URI.
         * @description # Arguments
         *     * `state` - Application state providing the identity service.
         *     * `auth_user` - Authenticated user enrolling in 2FA.
         *
         *     # Returns
         *     JSON with the TOTP setup data (including the QR/provisioning information).
         *
         *     # Errors
         *     Propagates identity-service errors, such as the user not being found.
         */
        post: operations["setup_2fa"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/2fa/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Verifies a TOTP code and activates 2FA for the authenticated user.
         * @description # Arguments
         *     * `state` - Application state providing the identity service.
         *     * `auth_user` - Authenticated user completing enrollment.
         *     * `payload` - TOTP code to validate.
         *
         *     # Returns
         *     JSON of the updated user with 2FA enabled.
         *
         *     # Errors
         *     Propagates an invalid-code error or identity-service failures.
         */
        post: operations["verify_2fa"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Authenticates with email and password, optionally returning a 2FA challenge.
         * @description When the identity service reports `requires_2fa`, the response contains the challenge and no
         *     cookies; otherwise auth cookies are attached to the `200 OK` response.
         *
         *     # Arguments
         *     * `state` - Application state providing the identity service and cookie TTL configuration.
         *     * `headers` - Request headers used to capture `User-Agent` and forwarded IP.
         *     * `payload` - Login credentials.
         *
         *     # Returns
         *     A `200 OK` login response, with cookies only when authentication completed without 2FA.
         *
         *     # Errors
         *     Propagates authentication failures such as invalid credentials or a suspended account.
         */
        post: operations["login"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/login-2fa": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Completes login by validating a TOTP code for a user that required 2FA.
         * @description On success issues access/refresh cookies just like a normal login.
         *
         *     # Arguments
         *     * `state` - Application state providing the identity service and cookie TTL configuration.
         *     * `headers` - Request headers used to capture `User-Agent` and forwarded IP.
         *     * `payload` - Challenge token and TOTP code.
         *
         *     # Returns
         *     A `200 OK` auth response with auth cookies attached.
         *
         *     # Errors
         *     Propagates invalid/expired 2FA code or session errors.
         */
        post: operations["login_2fa"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Ends the caller's current session and clears auth cookies.
         * @description # Arguments
         *     * `state` - Application state providing the identity service.
         *     * `auth_user` - Authenticated user/session to log out.
         *
         *     # Returns
         *     A `200 OK` message response with both auth cookies expired.
         *
         *     # Errors
         *     Propagates identity-service errors when the session cannot be invalidated.
         */
        post: operations["logout"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout-all": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Revokes every session belonging to the authenticated user and clears auth cookies.
         * @description # Arguments
         *     * `state` - Application state providing the identity service.
         *     * `auth_user` - User whose sessions should all be invalidated.
         *
         *     # Returns
         *     A `200 OK` message response with both auth cookies expired.
         *
         *     # Errors
         *     Propagates identity-service errors when sessions cannot be revoked.
         */
        post: operations["logout_all"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the authenticated user's profile wrapped in a `user` object.
         * @description # Arguments
         *     * `state` - Application state providing the identity service.
         *     * `auth_user` - Authenticated user whose profile is requested.
         *
         *     # Returns
         *     JSON of the form `{"user": {...}}` containing the current profile.
         *
         *     # Errors
         *     Propagates identity-service lookup errors, including user-not-found.
         */
        get: operations["me"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oauth/accounts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists external identities linked to the authenticated account.
         * @description Requires authentication.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `auth_user` - Authenticated caller whose identities are listed.
         *
         *     # Returns
         *     The caller's linked OAuth identities.
         *
         *     # Errors
         *     Returns [`AppError`] when OAuth is unconfigured or the service query fails.
         */
        get: operations["list_accounts"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oauth/accounts/{identity_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Unlinks an external identity from the authenticated account.
         * @description Requires authentication. Returns 204 on success, 404 when the identity is not linked,
         *     and 409 when removing it would leave the account without a usable sign-in method.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `auth_user` - Authenticated caller unlinking the identity.
         *     * `identity_id` - Linked identity id from the path.
         *
         *     # Returns
         *     `204 No Content` after unlinking.
         *
         *     # Errors
         *     Returns [`AppError`] for not-found, last-sign-in-method conflicts, or service failures.
         */
        delete: operations["unlink_account"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oauth/authorize/{provider_key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Starts an OAuth login and redirects the browser to the identity provider.
         * @description Unauthenticated. Generates a CSRF state value and sets it in a short-lived secure
         *     cookie before issuing a 303 redirect. An unknown or disabled provider yields 404.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `provider_key` - Provider key from the path.
         *
         *     # Returns
         *     A 303 redirect response carrying the state cookie.
         *
         *     # Errors
         *     Returns [`AppError`] for unknown providers, service failures, or invalid header values.
         */
        get: operations["authorize_login"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oauth/callback": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Handles the identity-provider redirect, completing login or account linking.
         * @description Unauthenticated. Validates the state against the cookie, exchanges the code upstream,
         *     and redirects to the web BFF with a one-use exchange code or a stable error code. The
         *     state cookie is always cleared. Invalid state yields 400.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `query` - Callback code/state/error parameters from the provider.
         *     * `headers` - Request headers used for the state cookie, user agent, and client IP.
         *
         *     # Returns
         *     A 303 redirect to the web BFF with the state cookie cleared.
         *
         *     # Errors
         *     Returns [`AppError`] for invalid state, upstream exchange failures, or invalid header values.
         */
        get: operations["oauth_callback"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oauth/exchange": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Exchanges a one-use OAuth handoff code for session credentials.
         * @description Unauthenticated. The response is marked `Cache-Control: no-store` to avoid caching
         *     credentials. Invalid, expired, or reused codes yield 401.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `payload` - Handoff code produced by the callback.
         *
         *     # Returns
         *     The exchanged session payload, uncached.
         *
         *     # Errors
         *     Returns [`AppError`] when the code is invalid, expired, or reused.
         */
        post: operations["exchange_handoff"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oauth/link/{provider_key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Starts linking an additional OAuth identity to the authenticated account.
         * @description Requires authentication. Returns the provider authorization URL that the client
         *     opens to complete linking; the account is bound via the state token.
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *     * `auth_user` - Authenticated caller linking the identity.
         *     * `provider_key` - Provider key from the path.
         *
         *     # Returns
         *     The provider authorization URL.
         *
         *     # Errors
         *     Returns [`AppError`] for unknown providers or service failures.
         */
        post: operations["authorize_link"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oauth/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists publicly visible OAuth providers enabled for sign-in.
         * @description Unauthenticated. Returns 200 with enabled providers, or 503 when OAuth is not
         *     configured (from [`oauth_service`]).
         *
         *     # Arguments
         *     * `state` - Application state providing the OAuth service.
         *
         *     # Returns
         *     Enabled provider summaries.
         *
         *     # Errors
         *     Returns [`AppError::ServiceUnavailable`] when OAuth is unconfigured or propagates
         *     service lookup failures.
         */
        get: operations["list_providers"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Rotates tokens using a refresh token from the JSON body or the refresh cookie.
         * @description # Arguments
         *     * `state` - Application state providing the identity service and cookie TTL configuration.
         *     * `headers` - Request headers that may carry the refresh cookie.
         *     * `body` - Optional JSON body carrying an explicit refresh token; takes precedence over cookie.
         *
         *     # Returns
         *     A `200 OK` token response with the rotated access/refresh cookies set.
         *
         *     # Errors
         *     Returns `Unauthorized` when no refresh token is supplied, and propagates invalid or expired
         *     token errors from the identity service.
         */
        post: operations["refresh"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/register": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Registers a new account and starts an authenticated session.
         * @description Captures the user agent and client IP for the session audit trail, delegates registration to the
         *     identity service, and sets auth cookies on the `201 Created` response.
         *
         *     # Arguments
         *     * `state` - Application state providing the identity service and cookie TTL configuration.
         *     * `headers` - Request headers used to capture `User-Agent` and forwarded IP.
         *     * `payload` - Registration details to validate and persist.
         *
         *     # Returns
         *     A `201 Created` JSON auth response with access/refresh cookies attached.
         *
         *     # Errors
         *     Propagates registration failures such as validation errors or an already-registered email.
         */
        post: operations["register"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/candidate-profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the authenticated user's stored candidate profile.
         * @description Requires authentication. When no profile row exists yet, an empty profile is
         *     returned rather than a 404. 401 comes from the auth extractor.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated caller whose profile row is read.
         *
         *     # Returns
         *     The stored profile, or an all-empty [`CandidateProfileDto`] when none exists.
         *
         *     # Errors
         *     Returns [`AppError::Database`] when the query fails or the stored row is malformed.
         */
        get: operations["get_candidate_profile"];
        /**
         * Validates and upserts the authenticated user's candidate profile.
         * @description Requires authentication. The record id is derived deterministically from the user
         *     id, so repeated calls overwrite the same profile. 400 is returned for invalid
         *     payloads and 401 from the auth extractor.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated caller whose profile is written.
         *     * `payload` - Candidate profile update to validate and persist.
         *
         *     # Returns
         *     The persisted profile as returned by the upsert (`RETURN AFTER`).
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for constraint violations and [`AppError::Database`]
         *     when the upsert fails or returns a missing/malformed row.
         */
        put: operations["update_candidate_profile"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Lists configured LLM providers for Tutor/Study Chat using backend credentials. */
        get: operations["list_tutor_providers"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm/providers/{provider_key}/models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Fetches available models for a configured LLM provider from the backend. */
        get: operations["list_tutor_provider_models"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/metrics/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns token-usage totals for the caller and, for admins, platform-wide totals and service
         *     gauges.
         * @description # Arguments
         *     * `state` - Application state providing the database, collector, and token-usage loader.
         *     * `auth_user` - Authenticated user whose role determines extra fields.
         *
         *     # Returns
         *     A summary with the user's token totals; `platform_token_totals` and `service_metrics` are
         *     populated only when the caller has the `admin` role.
         *
         *     # Errors
         *     Returns a database error when the role lookup or token-usage queries fail.
         */
        get: operations["metrics_summary"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/resume-uploads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the caller's completed resume uploads with cursor pagination.
         * @description Requires authentication. Supports a case-insensitive filename search and a signed
         *     cursor bound to the user scope and search fingerprint; an invalid or mismatched
         *     cursor yields 400. Returns newest-first results plus the total matching count.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and cursor signing secret.
         *     * `auth_user` - Authenticated caller whose uploads are listed.
         *     * `query` - Page limit, cursor, and optional search term.
         *
         *     # Returns
         *     A page of completed uploads with the next cursor and total count.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for invalid pagination/cursors and
         *     [`AppError::Database`] on query failures.
         */
        get: operations["list_resume_uploads"];
        put?: never;
        /**
         * Initiates a resumable resume upload by presigning a staging PUT URL.
         * @description Requires authentication. Enforces a 1 byte–5 MiB size and `application/pdf` content
         *     type, validates/sanitizes the filename, and records a `pending` upload with a staging
         *     key. The presigned URL expires after five minutes. 400 for invalid payloads, 401 from
         *     the auth extractor, 502 on storage failures.
         *
         *     # Arguments
         *     * `state` - Application state providing storage and the database.
         *     * `auth_user` - Authenticated caller owning the upload.
         *     * `payload` - Filename, declared size, and content type.
         *
         *     # Returns
         *     `201 Created` with the upload id, presigned upload URL, and expiry.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for size/content-type/filename violations,
         *     [`AppError::ExternalService`] for presign failures, and [`AppError::Database`] when
         *     recording the upload fails.
         */
        post: operations["create_resume_upload"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/resume-uploads/{upload_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Deletes a completed resume upload and its stored object.
         * @description Requires authentication and ownership. A transaction marks the record `deleting`
         *     after rejecting records referenced by a resume or job application (409). The object
         *     is then deleted from storage; on storage failure the record is restored to
         *     `completed`. Finally the metadata row is removed. Malformed ids yield 404.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and storage.
         *     * `auth_user` - Authenticated caller deleting the upload.
         *     * `raw_upload_id` - Upload id from the path.
         *
         *     # Returns
         *     `204 No Content` after the object and metadata are removed.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] for unknown/malformed ids, [`AppError::Conflict`] when
         *     referenced or the object key is unavailable, and [`AppError::Database`] on query failures.
         */
        delete: operations["delete_resume_upload"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/resume-uploads/{upload_id}/complete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Finalizes a staged resume upload after validating the stored object.
         * @description Requires authentication and ownership. Verifies the staging object's size and
         *     content type, copies it to the final key, re-checks the final size/content type and
         *     `%PDF` magic bytes (deleting the final object on any failure), then CAS-updates the
         *     record from `pending` to `completed`. Already-completed uploads return success
         *     idempotently; concurrent completion conflicts yield 409. 400 for validation
         *     failures, 403 for non-owners, 404 for unknown ids, and 502 for storage failures.
         *
         *     # Arguments
         *     * `state` - Application state providing storage and the database.
         *     * `auth_user` - Authenticated caller completing the upload.
         *     * `raw_upload_id` - Upload id from the path.
         *
         *     # Returns
         *     The upload id and its `completed` status.
         *
         *     # Errors
         *     Returns [`AppError`] for not-found, forbidden, conflict, validation, storage, or
         *     database failures as described above.
         */
        post: operations["complete_resume_upload"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/resume-uploads/{upload_id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Streams a completed resume PDF to its owner.
         * @description Requires authentication; the query is scoped to the caller's user id and completed
         *     records only, so other users' uploads appear as 404. Only final object keys are
         *     served. The response is `application/pdf` with an attachment filename and `no-store`.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and storage.
         *     * `auth_user` - Authenticated caller requesting the download.
         *     * `raw_upload_id` - Upload id from the path.
         *
         *     # Returns
         *     A streaming PDF response.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] for unknown/malformed/foreign ids,
         *     [`AppError::Conflict`] when the object key is missing or not final, and storage or
         *     response-building errors.
         */
        get: operations["download_resume_upload"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/saved-jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * `GET /api/v1/saved-jobs` — lists the authenticated user's non-dismissed saved jobs with cursor
         *     pagination and optional text search.
         * @description # Arguments
         *     * `State(s)` — application state with DB and JWT configuration.
         *     * `a` — authenticated user; results are scoped to them.
         *     * `Query(q)` — `limit`, opaque `cursor`, and free-text `q`.
         *
         *     # Returns
         *     A page of saved-job DTOs (with linked application lifecycle fields) in descending creation
         *     order, the next cursor when more rows exist, and the total non-dismissed count.
         *
         *     # Errors
         *     Returns `400` for an invalid limit, filter, or cursor, and database errors when the page or
         *     count query fails.
         */
        get: operations["list_saved_jobs"];
        put?: never;
        /**
         * `POST /api/v1/saved-jobs` — saves a job posting, or merges it into an existing saved job with
         *     the same canonical URL.
         * @description Validates the source URL against LinkedIn/TopCV, canonicalizes it, validates all optional
         *     fields, and either creates a new `awaiting_approval` row or delegates to
         *     [`merge_existing_saved_job`].
         *
         *     # Arguments
         *     * `State(s)` — application state with the DB client.
         *     * `a` — authenticated owner of the saved job.
         *     * `Json(p)` — source URL plus optional job facts and contact/application URLs.
         *
         *     # Returns
         *     `201 Created` with the new saved job, or `200 OK` with the merged existing saved job.
         *
         *     # Errors
         *     Returns `400` for an invalid URL, email, or oversized field, and `409` when the duplicate merge
         *     conflicts with a terminal application or a write loses a race.
         */
        post: operations["create_saved_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/saved-jobs/{id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * `POST /api/v1/saved-jobs/{id}/approve` — approves a saved job so an application can be
         *     prepared from it.
         * @description Idempotent: approving an already approved job returns it unchanged.
         *
         *     # Arguments
         *     * `State(s)` — application state with the DB client.
         *     * `a` — authenticated owner.
         *     * `Path(id)` — saved-job record ID.
         *
         *     # Returns
         *     `200 OK` with the approved saved job.
         *
         *     # Errors
         *     Returns `404` when the job is missing or not owned, and `409` when it is dismissed or the state
         *     changes concurrently.
         */
        post: operations["approve_saved_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/saved-jobs/{id}/dismiss": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * `POST /api/v1/saved-jobs/{id}/dismiss` — dismisses a saved job that has no application.
         * @description Dismissal is rejected when any application (linked by ID or matching canonical URL) exists for
         *     the job. Repeating dismissal on an already dismissed job returns it unchanged.
         *
         *     # Arguments
         *     * `State(s)` — application state with the DB client.
         *     * `a` — authenticated owner.
         *     * `Path(id)` — saved-job record ID.
         *
         *     # Returns
         *     `200 OK` with the dismissed saved job.
         *
         *     # Errors
         *     Returns `404` when the job is missing or not owned, and `409` when an application exists or the
         *     state changes concurrently.
         */
        post: operations["dismiss_saved_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/saved-jobs/{id}/prepare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * `POST /api/v1/saved-jobs/{id}/prepare` — turns an approved saved job into a prepared job
         *     application.
         * @description Requires role title, company name, and job description on the saved job, resolves the contact
         *     email, validates the resume upload, and then either reuses/re-prepares an existing application
         *     for the same job or creates and links a new one. Retries with identical inputs are idempotent.
         *
         *     # Arguments
         *     * `State(s)` — application state with DB, identity, and config services.
         *     * `a` — authenticated owner.
         *     * `Path(id)` — saved-job record ID.
         *     * `Json(p)` — resume upload, application method, and optional contact email.
         *
         *     # Returns
         *     `200 OK` with the linked or newly created application DTO.
         *
         *     # Errors
         *     Returns `404` when the job is missing or not owned, `400` for invalid IDs/emails/URLs, and
         *     `409` when the job is not approved, lacks required details, conflicts with an existing linked
         *     application, or a write loses a race.
         */
        post: operations["prepare_saved_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/llm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the caller's LLM provider configuration, including shared and inherited entries.
         * @description Requires authentication. For each known provider the user's own config wins;
         *     otherwise an admin-shared config is reported as inherited. Admin users see every
         *     stored config as their own; non-admins additionally read `is_shared = true` rows.
         *     Keys are decrypted only to compute masked display values.
         *
         *     # Arguments
         *     * `state` - Application state providing identity, database, and encryption services.
         *     * `auth_user` - Authenticated caller whose configuration is listed.
         *
         *     # Returns
         *     One [`LlmConfigItemDto`] per known provider, always in the fixed provider order.
         *
         *     # Errors
         *     Propagates identity lookup and database query failures.
         */
        get: operations["get_llm_settings"];
        /**
         * Creates or updates one LLM provider configuration for the authenticated user.
         * @description Requires authentication. The provider name is case-normalised and must be one of
         *     the supported providers. Omitted or blank API keys preserve the stored secret;
         *     omitted optional fields fall back to existing values. Only admins may mark a
         *     configuration shared; non-admins always store `is_shared = false`. 400 is returned
         *     for unsupported providers and 403 for non-admins attempting to share.
         *
         *     # Arguments
         *     * `state` - Application state providing identity, database, and encryption services.
         *     * `auth_user` - Authenticated caller owning the configuration.
         *     * `payload` - Provider configuration to upsert.
         *
         *     # Returns
         *     The resulting configuration with masked key metadata.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for unsupported providers and [`AppError::Database`]
         *     when the read or upsert query fails.
         */
        put: operations["upsert_llm_setting"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/llm/models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Discovers available models for a provider by querying its `/models` endpoint.
         * @description Requires authentication. The base URL is taken from the payload or a provider
         *     default, passed through [`resolve_public_model_url`], and contacted with redirects
         *     disabled, no proxy, a five-second timeout, and DNS pinned to the verified addresses.
         *     A caller-supplied API key is sent as a bearer token. On a failed or non-success
         *     response, a static per-provider fallback list is returned instead of an error.
         *
         *     # Arguments
         *     * `state` - Application state (unused by this handler).
         *     * `auth_user` - Authenticated caller (authorization only).
         *     * `payload` - Provider key, optional base URL override, and optional API key.
         *
         *     # Returns
         *     The provider's JSON model listing, or a `{ "data": [...] }` fallback document.
         *
         *     # Errors
         *     Returns [`AppError::Forbidden`] for SSRF-rejected URLs and [`AppError::Internal`]
         *     when the HTTP client cannot be built.
         */
        post: operations["discover_models"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/llm/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Merges enabled system providers and the caller's BYOK overrides into one list.
         * @description Requires authentication. For each enabled system provider the active key source is
         *     reported as `user`, `system`, or `none`, based on which encrypted key exists. Known
         *     default providers missing from the system list are appended with source `none` so
         *     the UI can always render the standard providers.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated caller whose overrides are merged.
         *
         *     # Returns
         *     A [`ProviderStatusItemDto`] per system provider followed by any missing defaults.
         *
         *     # Errors
         *     Returns [`AppError::Database`] when either provider query fails.
         */
        get: operations["get_combined_providers"];
        /**
         * Creates or updates the caller's BYOK credentials for one provider.
         * @description Requires authentication. The provider key is lower-cased and the record id is
         *     derived from the user id and provider key. A supplied base URL is validated against
         *     SSRF protections before being stored; blank base URLs clear the override while an
         *     omitted one preserves the existing value. Key handling follows
         *     [`resolve_user_provider_key`].
         *
         *     # Arguments
         *     * `state` - Application state providing the database, encryption, and SSRF config.
         *     * `auth_user` - Authenticated caller owning the override.
         *     * `payload` - Provider key, optional API key, and optional base URL.
         *
         *     # Returns
         *     `200 OK` once the override is persisted.
         *
         *     # Errors
         *     Returns [`AppError`] for SSRF/URL validation failures, encryption failures, or
         *     database errors from the read/upsert queries.
         */
        put: operations["upsert_user_provider"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/llm/providers/{provider_key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Deletes the caller's BYOK override for one provider, reverting to admin configuration.
         * @description Requires authentication. Idempotent; the provider path segment is lower-cased and
         *     combined with the user id to form the record id.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated caller whose override is removed.
         *     * `provider_key` - Provider identifier from the URL path.
         *
         *     # Returns
         *     `200 OK` once the delete statement executes.
         *
         *     # Errors
         *     Returns [`AppError::Database`] when the delete query fails.
         */
        delete: operations["delete_user_provider"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/llm/routing": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the caller's per-slot model routing matrix.
         * @description Requires authentication. A missing record or unparsable slots value degrades to an
         *     empty map rather than an error.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated caller whose routing is read.
         *
         *     # Returns
         *     The stored slot-to-configuration mapping, or an empty map when none is stored.
         *
         *     # Errors
         *     Returns [`AppError::Database`] when the routing query fails.
         */
        get: operations["get_user_routing"];
        /**
         * Replaces the caller's per-slot model routing matrix.
         * @description Requires authentication. The whole slot map is serialised and upserted under the
         *     user's routing record, overwriting any previous matrix.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated caller whose routing is written.
         *     * `payload` - Complete slot-to-configuration mapping to persist.
         *
         *     # Returns
         *     `200 OK` once the upsert executes.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] if the slots cannot be serialised and
         *     [`AppError::Database`] when the upsert query fails.
         */
        put: operations["update_user_routing"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/llm/{provider}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Deletes the authenticated user's configuration for one LLM provider.
         * @description Requires authentication. Idempotent: deleting a missing row still succeeds. The
         *     provider path segment is case-normalised before deletion.
         *
         *     # Arguments
         *     * `state` - Application state providing the database client.
         *     * `auth_user` - Authenticated caller whose config is deleted.
         *     * `provider` - Provider identifier from the URL path.
         *
         *     # Returns
         *     `200 OK` once the delete statement executes.
         *
         *     # Errors
         *     Returns [`AppError::Database`] when the delete query fails.
         */
        delete: operations["delete_llm_setting"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the authenticated user's profile (id, email, name, role).
         * @description Requires authentication via [`AuthenticatedUser`]; the user is loaded from the
         *     identity service by the authenticated id. 401 is produced by the extractor when
         *     the request is unauthenticated.
         *
         *     # Arguments
         *     * `state` - Application state providing the identity service.
         *     * `auth_user` - Authenticated caller whose profile is returned.
         *
         *     # Returns
         *     The caller's profile as [`UserProfileResponseDto`].
         *
         *     # Errors
         *     Propagates identity lookup failures (e.g. user not found, database errors).
         */
        get: operations["get_profile"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/usage/tokens": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns paginated token-usage records for the authenticated user.
         * @description Requires authentication. Filter aliases (`q`/`search`, `provider`/`model_provider`,
         *     `agent`/`agent_id`, and the date aliases) are resolved, dates normalized, and the
         *     limit clamped to `1..=100` (default 25). Results are ordered newest-first with a
         *     keyset cursor; totals cover the whole user scope independently of page and cursor.
         *
         *     # Arguments
         *     * `state` - Application state providing the database.
         *     * `auth_user` - Authenticated caller whose usage is returned.
         *     * `query` - Pagination, search, and filter parameters.
         *
         *     # Returns
         *     A page of usage rows with scope-wide totals and the next cursor.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for malformed cursors/dates and
         *     [`AppError::Database`] on query failures.
         */
        get: operations["user_token_usage"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the workflow definitions available to the caller.
         * @description Requires authentication. Definitions are fetched from the intelligence service.
         *
         *     # Arguments
         *     * `state` - Application state providing the gRPC client.
         *     * `_auth_user` - Authenticated caller (authorization only).
         *
         *     # Returns
         *     All workflow definitions.
         *
         *     # Errors
         *     Propagates intelligence/gRPC failures as [`AppError`].
         */
        get: operations["list_workflows"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists a page of the caller's workflow runs, optionally filtered by workspace, status,
         *     and run type.
         * @description Requires authentication. The run id page is resolved by the workflow service using
         *     the caller's id (enforcing ownership), then hydrated from intelligence; upstream runs
         *     outside the requested ids are dropped with a warning. A limit outside `1..=100`
         *     yields 400; a workspace the caller does not own yields 403/404.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller whose runs are listed.
         *     * `query` - Workspace/status/type filters plus limit and cursor.
         *
         *     # Returns
         *     A page of runs in the order returned by the workflow service, with the next cursor.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for an invalid limit and propagates service/gRPC errors.
         */
        get: operations["list_workflow_runs"];
        put?: never;
        /**
         * Starts a new workflow run in a workspace owned by the caller.
         * @description Requires authentication and verifies workspace ownership before forwarding to the
         *     workflow service. An `Idempotency-Key` header is forwarded so retries dedupe; an
         *     unknown workflow id yields 400 and reused keys with different requests yield 409.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and workflow service.
         *     * `auth_user` - Authenticated caller starting the run.
         *     * `headers` - Request headers, read for `Idempotency-Key`.
         *     * `payload` - Workflow and workspace identifiers.
         *
         *     # Returns
         *     `201 Created` with the newly created run.
         *
         *     # Errors
         *     Returns [`AppError`] for ownership/authorization failures, unknown workflows,
         *     idempotency conflicts, or intelligence errors.
         */
        post: operations["trigger_workflow_run"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns a snapshot of one workflow run owned by the caller.
         * @description Requires authentication and run ownership authorization. The response is verified to
         *     reference the requested run before ids are normalised.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *
         *     # Returns
         *     The run snapshot.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and
         *     [`AppError::ExternalService`] on contract mismatch.
         */
        get: operations["get_workflow_run"];
        put?: never;
        post?: never;
        /** Permanently deletes a workflow run owned by the caller. */
        delete: operations["delete_workflow_run"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/agents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists a page of agent executions for a run owned by the caller.
         * @description Requires authentication and run ownership authorization. Cursor and limit are
         *     validated (`1..=100`), and each agent is verified to reference the authorized run.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `query` - Optional cursor and page size.
         *
         *     # Returns
         *     A page of agent executions.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for bad cursor/limit, [`AppError::NotFound`] when
         *     unauthorized/unknown, and [`AppError::ExternalService`] on run mismatch.
         */
        get: operations["list_workflow_run_agents"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/agents/{execution_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns details for one agent execution within a run owned by the caller.
         * @description Requires authentication and run ownership authorization; the execution is verified
         *     to reference the authorized run.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `execution_id` - Agent execution id from the path.
         *
         *     # Returns
         *     The agent execution details.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and
         *     [`AppError::ExternalService`] if the execution references another run.
         */
        get: operations["get_workflow_run_agent"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/agents/{execution_id}/tools": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists tool invocations for one agent execution in a run owned by the caller.
         * @description Requires authentication and run ownership authorization. The agent is first fetched
         *     and verified, then the tool page is requested with a validated cursor and limit; any
         *     invocation referencing another execution is rejected as a contract mismatch.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `execution_id` - Agent execution id from the path.
         *     * `query` - Optional cursor and page size.
         *
         *     # Returns
         *     A page of tool invocations for the execution.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for bad cursor/limit, [`AppError::NotFound`] when
         *     unauthorized/unknown, and [`AppError::ExternalService`] on run/execution mismatch.
         */
        get: operations["list_workflow_run_agent_tools"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/artifacts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists a page of artifacts produced by a run owned by the caller.
         * @description Requires authentication and run ownership authorization. Cursor and limit are
         *     validated (`1..=100`), and every artifact is verified to reference the run.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `query` - Optional cursor and page size.
         *
         *     # Returns
         *     A page of artifacts.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for bad cursor/limit, [`AppError::NotFound`] when
         *     unauthorized/unknown, and [`AppError::ExternalService`] on run mismatch.
         */
        get: operations["get_workflow_run_artifacts"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Requests cancellation of a run owned by the caller.
         * @description Requires authentication and run ownership authorization. Idempotent: cancelling an
         *     already-cancelled run returns its current state. The returned run is verified to
         *     reference the authorized run.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *
         *     # Returns
         *     The run state after cancellation.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown (nothing is forwarded
         *     upstream) and [`AppError::ExternalService`] on contract mismatch.
         */
        post: operations["cancel_workflow_run"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/delegations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists a page of delegations for a run owned by the caller.
         * @description Requires authentication and run ownership authorization. Cursor and limit are
         *     validated (`1..=100`), and every delegation is verified to reference the run.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `query` - Optional cursor and page size.
         *
         *     # Returns
         *     A page of delegations.
         *
         *     # Errors
         *     Returns [`AppError::Validation`] for bad cursor/limit, [`AppError::NotFound`] when
         *     unauthorized/unknown, and [`AppError::ExternalService`] on run mismatch.
         */
        get: operations["get_workflow_run_delegations"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/delegations/graph": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the agent delegation graph for a run owned by the caller.
         * @description Requires authentication and run ownership authorization.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *
         *     # Returns
         *     The delegation graph for the run.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and propagates gRPC errors.
         */
        get: operations["get_workflow_run_delegation_graph"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Streams a run's execution events as server-sent events.
         * @description Requires authentication and run ownership authorization. Resumption starts after
         *     `after_seq`, falling back to the `Last-Event-ID` header and then 0. Frames carry the
         *     sequence as SSE `id`, the event type as `event`, and the event JSON as `data`, with a
         *     15-second keep-alive.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `headers` - Request headers, read for `Last-Event-ID`.
         *     * `run_id` - Run id from the path.
         *     * `query` - Optional `after_seq` resume cursor.
         *
         *     # Returns
         *     An SSE stream of execution events.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and propagates gRPC errors.
         */
        get: operations["workflow_run_events"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/events/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns historical execution events for a run owned by the caller.
         * @description Requires authentication and run ownership authorization. Defaults to `after_seq = 0`
         *     and `limit = 50`; each event is verified to reference the authorized run.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `query` - Optional starting sequence and page size.
         *
         *     # Returns
         *     A page of historical events.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and
         *     [`AppError::ExternalService`] if an event references another run.
         */
        get: operations["get_workflow_run_events_history"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/graph": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the task dependency graph for a run owned by the caller.
         * @description Requires authentication and run ownership authorization.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *
         *     # Returns
         *     The task graph for the run.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and propagates gRPC errors.
         */
        get: operations["get_workflow_run_graph"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns a page of execution logs for a run owned by the caller.
         * @description Requires authentication and run ownership authorization. Defaults to 100 entries;
         *     every returned log entry is checked to reference the authorized run.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `query` - Cursor, limit, severity, task, and execution filters.
         *
         *     # Returns
         *     A page of logs.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and
         *     [`AppError::ExternalService`] if an entry references another run.
         */
        get: operations["get_workflow_run_logs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/tasks/{task_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns details for one task within a run owned by the caller.
         * @description Requires authentication and run ownership authorization; the task is verified to
         *     reference the authorized run.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `task_id` - Task id from the path.
         *
         *     # Returns
         *     The task details.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and
         *     [`AppError::ExternalService`] if the task references another run.
         */
        get: operations["get_workflow_run_task"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/runs/{run_id}/tools/{tool_invocation_id}/output": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns a chunk of a tool invocation's output.
         * @description Requires authentication and run ownership authorization. Defaults to offset 0 and
         *     limit 1000; the response is verified to reference the requested invocation.
         *
         *     # Arguments
         *     * `state` - Application state providing the workflow service and gRPC client.
         *     * `auth_user` - Authenticated caller.
         *     * `run_id` - Run id from the path.
         *     * `tool_invocation_id` - Tool invocation id from the path.
         *     * `query` - Optional byte offset and chunk size.
         *
         *     # Returns
         *     The requested output chunk.
         *
         *     # Errors
         *     Returns [`AppError::NotFound`] when unauthorized/unknown and
         *     [`AppError::ExternalService`] if the response references another invocation.
         */
        get: operations["get_workflow_run_tool_output"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the caller's workspaces with optional status filter, search, and cursor pagination.
         * @description The cursor is bound to the user's scope and a fingerprint of the search term and status, and is
         *     re-encoded from the last returned row when more results exist. Ordering and the exact page
         *     semantics are delegated to the workspace service.
         *
         *     # Arguments
         *     * `state` - Application state providing the workspace service and signing secret.
         *     * `auth_user` - Owner whose workspaces are listed.
         *     * `query` - Page size, optional cursor, search text, and optional status filter.
         *
         *     # Returns
         *     A page of workspace responses, optional next cursor, and total matching count.
         *
         *     # Errors
         *     Returns validation errors for bad limits/q/cursors and propagates workspace-service errors.
         */
        get: operations["list_workspaces"];
        put?: never;
        /**
         * Creates a workspace for the caller, optionally attaching a completed resume upload, resume text,
         *     and job description, then kicks off the preparation workflow.
         * @description When `resume_upload_id` is supplied it must be a UUID owned by the caller with `completed`
         *     status, and it cannot be combined with `resume_text`. Workspace, resume, and job-description
         *     writes are committed in one transaction; transient write conflicts are retried up to three
         *     times, and the upload is guarded by a compare-and-swap on `updated_at`. A failed workflow start
         *     marks the workspace `failed` rather than failing the request.
         *
         *     # Arguments
         *     * `state` - Application state providing services, database, and gRPC client.
         *     * `auth_user` - Owner of the new workspace.
         *     * `payload` - Validated workspace creation input.
         *
         *     # Returns
         *     `201 Created` with the workspace response reflecting its initial pipeline state.
         *
         *     # Errors
         *     Returns `Validation` for bad upload ids or conflicting resume inputs, `Forbidden` for an upload
         *     not owned by the caller, `Conflict` for non-completed or concurrently modified uploads, and
         *     database errors for failed transactions.
         */
        post: operations["create_workspace"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns aggregate pipeline statistics for the authenticated user's workspaces.
         * @description # Arguments
         *     * `state` - Application state providing the workspace service.
         *     * `auth_user` - User whose workspace stats are computed.
         *
         *     # Returns
         *     JSON workspace statistics for that user.
         *
         *     # Errors
         *     Propagates workspace-service query errors.
         */
        get: operations["get_workspace_stats"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns a single workspace owned by the caller.
         * @description # Arguments
         *     * `state` - Application state providing the workspace service.
         *     * `auth_user` - Owner expected to match the workspace.
         *     * `id` - Workspace id, optionally `workspace:`-prefixed.
         *
         *     # Returns
         *     JSON with the workspace's current pipeline details.
         *
         *     # Errors
         *     Returns `NotFound` (or authorization errors) from the workspace service when the workspace is
         *     missing or not owned by the caller.
         */
        get: operations["get_workspace"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/chat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Answers a candidate's study question grounded in the active lesson or workspace RAG context. */
        post: operations["workspace_tutor_chat"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/claims": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the workspace's research claims newest-first with search and cursor pagination.
         * @description Search matches statement, claim type, or evidence snippet. The cursor is bound to the workspace
         *     scope and a fingerprint of the search term; ordering is descending `(created_at, id)`.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and signing secret.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `query` - Page size, optional cursor, and optional search term.
         *
         *     # Returns
         *     The claim page, optional next cursor, and total matching count.
         *
         *     # Errors
         *     Returns validation errors for bad limits/q/cursors, database errors, and ownership-check errors.
         */
        get: operations["get_workspace_claims"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/company": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the company research dossier for the workspace.
         * @description Loads the stored dossier, fills `company_name` from the workspace when absent, removes the raw
         *     `sources`/`claims` arrays, and stamps the workspace id onto the response.
         *
         *     # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *
         *     # Returns
         *     The structured company dossier.
         *
         *     # Errors
         *     Returns `NotFound` when no dossier or company name exists, `Database` for malformed data or
         *     query failures, and ownership-check errors.
         */
        get: operations["get_workspace_company"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Streams workspace phase/progress changes to the client as server-sent events.
         * @description Authorizes ownership first, then polls the workspace row every 500 ms and emits a `progress`
         *     event whenever the phase or percentage changes. The stream ends after a `ready` or `failed`
         *     phase and sends keep-alive pings every 15 seconds while open.
         *
         *     # Arguments
         *     * `state` - Application state containing the SurrealDB client.
         *     * `auth_user` - Authenticated caller, used for the ownership check.
         *     * `id` - Workspace id from the path, optionally `workspace:`-prefixed.
         *
         *     # Returns
         *     An SSE response carrying progress events for the workspace.
         *
         *     # Errors
         *     Returns the error from the ownership check when the caller may not read this workspace.
         */
        get: operations["workspace_events"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/import-jd": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Records a placeholder job description for a role imported from an external URL.
         * @description The row is written with a provisional title and `raw_text` marker so a later extraction step
         *     can fill in the details; it is not fetched here. If `custom_title` is absent, "Imported Role" is
         *     used.
         *
         *     # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Authenticated caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `payload` - Source URL and optional title override.
         *
         *     # Returns
         *     JSON confirming the import with the workspace id, `imported` status, and source URL.
         *
         *     # Errors
         *     Propagates ownership-check errors and returns a database error when the placeholder record
         *     cannot be written.
         */
        post: operations["import_job_description_url"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/knowledge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the workspace knowledge graph, paginating skills (nodes) and skill relations (edges)
         *     independently by record id.
         * @description Each stream uses a cursor bound to the workspace scope and a fixed filter fingerprint, an
         *     ascending id order, and one-row lookahead to decide completion. Clients track
         *     `nodes_done`/`edges_done`; supplying a cursor together with its "done" flag is rejected.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and signing secret.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `query` - Page size, independent node/edge cursors, and completion flags.
         *
         *     # Returns
         *     A page of nodes and edges with next cursors and per-stream completion flags.
         *
         *     # Errors
         *     Returns validation errors for out-of-range limits, cursors supplied with a completed stream, or
         *     invalid/mismatched cursors; database errors for failed queries or malformed rows; and
         *     ownership-check errors.
         */
        get: operations["get_workspace_knowledge"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/learning": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the workspace's learning units in creation order with search and cursor pagination.
         * @description Search matches the lowercased title or skill. The cursor is bound to the workspace scope and a
         *     fingerprint of the search term; a one-row lookahead and a total-count query accompany the page.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and signing secret.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `query` - Page size, optional cursor, and optional search term.
         *
         *     # Returns
         *     The learning-unit page, optional next cursor, and total matching count.
         *
         *     # Errors
         *     Returns validation errors for bad limits/q/cursors, database errors, and ownership-check errors.
         */
        get: operations["get_workspace_learning"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/learning/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Counts the workspace's learning units in total and how many are completed.
         * @description # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *
         *     # Returns
         *     Totals in `total` and `completed` fields.
         *
         *     # Errors
         *     Returns database errors for failed aggregation or malformed rows, and ownership-check errors.
         */
        get: operations["get_workspace_learning_stats"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/learning/{lesson_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns one learning unit belonging to the workspace.
         * @description # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `lesson_id` - Learning-unit id from the path.
         *
         *     # Returns
         *     The normalized learning unit.
         *
         *     # Errors
         *     Returns `NotFound` when the unit is absent from the workspace, `Database` for malformed rows or
         *     query failures, and ownership-check errors.
         */
        get: operations["get_workspace_learning_unit"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/learning/{lesson_id}/deepen": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Expands a single learning unit on-demand with deeper sessions and RAG evidence. */
        post: operations["deepen_workspace_learning_unit"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/learning/{lesson_id}/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Returns a single `learning_session` (or legacy chapter fallback) with prev/next navigation ids. */
        get: operations["get_workspace_learning_session"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/learning/{lesson_id}/sessions/{session_id}/toggle": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Toggles a `learning_session` record's `completed` flag within the workspace. */
        put: operations["toggle_learning_session_completed"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/learning/{lesson_id}/toggle": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Toggles a learning unit's `completed` flag within the workspace and returns the new state.
         * @description Reads the current value, flips it, and applies a conditional update scoped to the workspace.
         *
         *     # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `lesson_id` - Learning-unit id from the path.
         *
         *     # Returns
         *     JSON with the lesson id and its new `completed` value.
         *
         *     # Errors
         *     Returns `NotFound` when the unit is missing before or after the update, and database errors for
         *     read/update failures; also propagates ownership-check errors.
         */
        put: operations["toggle_learning_unit_completed"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/match": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the workspace's match analysis, or an empty zero-match analysis when none exists.
         * @description Record id fields are normalized before returning so stored references serialize as plain ids.
         *
         *     # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *
         *     # Returns
         *     JSON containing the match ratios, strengths, gaps, risks, and wording improvements.
         *
         *     # Errors
         *     Propagates ownership-check errors and database errors from the match-analysis query.
         */
        get: operations["get_workspace_match"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/objective": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Updates a workspace's current objective and asks the latest workflow run to resume preparation.
         * @description The ownership check runs first. If a latest run exists, a resume-plan request is sent; failures
         *     there are logged and do not fail the HTTP request.
         *
         *     # Arguments
         *     * `state` - Application state providing the workspace service, database, and gRPC client.
         *     * `auth_user` - Owner expected to match the workspace.
         *     * `id` - Workspace id, optionally `workspace:`-prefixed.
         *     * `payload` - New objective prompt.
         *
         *     # Returns
         *     JSON confirming the workspace id, new objective, and `updated` status.
         *
         *     # Errors
         *     Returns ownership/not-found errors before any write, and a database error if the objective
         *     update fails.
         */
        patch: operations["update_workspace_objective"];
        trace?: never;
    };
    "/api/v1/workspaces/{id}/qa": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Answers a natural-language question from the workspace's stored claims and sources only.
         * @description Performs keyword retrieval over claims (up to 5) and sources (up to 3), and composes a cited
         *     answer. If nothing matches, returns a refusal explaining that no verified evidence exists
         *     rather than generating unsupported content.
         *
         *     # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `payload` - Question to answer.
         *
         *     # Returns
         *     JSON with the query, answer, cited sources/claims, and an evidence-sufficiency flag.
         *
         *     # Errors
         *     Propagates ownership-check errors and database errors from loading claims or sources.
         */
        post: operations["ask_workspace_knowledge_qa"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/questions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the workspace's interview questions newest-first with search and cursor pagination.
         * @description Search matches the lowercased question text or category. The cursor is bound to the workspace
         *     scope and a fingerprint of the search term, with descending `(created_at, id)` ordering.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and signing secret.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `query` - Page size, optional cursor, and optional search term.
         *
         *     # Returns
         *     The question page, optional next cursor, and total matching count.
         *
         *     # Errors
         *     Returns validation errors for bad limits/q/cursors, database errors, and ownership-check errors.
         */
        get: operations["get_workspace_questions"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/questions/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Counts the workspace's interview questions in total and grouped by category and difficulty.
         * @description # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *
         *     # Returns
         *     Total counts plus maps keyed by category and difficulty.
         *
         *     # Errors
         *     Returns database errors for failed aggregation or malformed rows (missing category,
         *     difficulty, or count), and ownership-check errors.
         */
        get: operations["get_workspace_question_stats"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/questions/{question_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns a single interview question belonging to the workspace.
         * @description # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `question_id` - Interview-question id from the path.
         *
         *     # Returns
         *     The normalized interview question.
         *
         *     # Errors
         *     Returns `NotFound` when the question is absent, `Database` for malformed rows or query failures,
         *     and ownership-check errors.
         */
        get: operations["get_workspace_question"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/role": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns the workspace's job-description role details, falling back to workspace fields.
         * @description # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Authenticated caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *
         *     # Returns
         *     JSON with the role title, company, summary, raw text, requirements, and responsibilities; empty
         *     lists and strings are returned when no job description exists.
         *
         *     # Errors
         *     Propagates ownership-check errors and database errors from loading the job description or
         *     workspace.
         */
        get: operations["get_workspace_role"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Lists the workspace's research source citations newest-first with search and cursor pagination.
         * @description Search matches title, URL, domain, or snippet. The cursor is bound to the workspace scope and a
         *     fingerprint of the search term; ordering is descending `(retrieved_at, id)`.
         *
         *     # Arguments
         *     * `state` - Application state providing the database and signing secret.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `query` - Page size, optional cursor, and optional search term.
         *
         *     # Returns
         *     The source page, optional next cursor, and total matching count.
         *
         *     # Errors
         *     Returns validation errors for bad limits/q/cursors, database errors, and ownership-check errors.
         */
        get: operations["get_workspace_sources"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workspaces/{id}/sources/{source_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Returns a single research source belonging to the workspace.
         * @description # Arguments
         *     * `state` - Application state containing the database client.
         *     * `auth_user` - Caller used for the ownership check.
         *     * `id` - Workspace id from the path.
         *     * `source_id` - Source id from the path.
         *
         *     # Returns
         *     The normalized source citation.
         *
         *     # Errors
         *     Returns `NotFound` when the source is absent, database errors for query or row-shape failures,
         *     and ownership-check errors.
         */
        get: operations["get_workspace_source"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Serves Prometheus metrics after validating a dedicated bearer token.
         * @description The endpoint is disabled (returning unauthorized) when no non-empty
         *     `prometheus_metrics_token` is configured. Comparison of the supplied token is constant-time.
         *
         *     # Arguments
         *     * `state` - Application state providing the collector and configured metrics token.
         *     * `headers` - Request headers expected to contain `Authorization: Bearer <token>`.
         *
         *     # Returns
         *     The exposition text with content type `text/plain; version=0.0.4; charset=utf-8`.
         *
         *     # Errors
         *     Returns `Unauthorized` when metrics are disabled, the header is missing/malformed, or the token
         *     does not match.
         */
        get: operations["prometheus_metrics"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        AdminPipelineItemDto: {
            company_name: string;
            created_at: string;
            current_phase: string;
            execution?: unknown;
            /** Format: int64 */
            progress_percent: number;
            role_title: string;
            status: string;
            workspace_id: string;
        };
        AdminPipelineListResponseDto: {
            next_cursor?: string | null;
            pipelines: components["schemas"]["AdminPipelineItemDto"][];
            /** Format: int64 */
            total_count: number;
        };
        AdminPipelineLogsResponseDto: {
            logs: unknown[];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
            workspace_id: string;
        };
        AdminProviderDto: {
            allowed_models: string[];
            base_url?: string | null;
            encrypted_api_key?: string | null;
            has_key: boolean;
            is_enabled: boolean;
            name: string;
            provider_key: string;
        };
        AdminUserListResponseDto: {
            items: components["schemas"]["AdminUserSummaryDto"][];
            total: number;
        };
        AdminUserSummaryDto: {
            created_at: string;
            email: string;
            id: string;
            name: string;
            role: string;
            status: string;
            totp_enabled: boolean;
            updated_at: string;
        };
        AgentExecution: {
            agent_id: string;
            artifact_ids?: string[];
            budgets?: components["schemas"]["ExecutionBudgets"];
            budgets_used?: components["schemas"]["ExecutionBudgetsUsed"];
            child_execution_ids?: string[];
            completed_at?: string | null;
            current_activity?: string | null;
            /** Format: int64 */
            delegation_depth?: number;
            error?: string | null;
            id: string;
            model_name?: string;
            model_provider?: string;
            notes?: components["schemas"]["ExecutionNote"][];
            objective?: string;
            parent_execution_id?: string | null;
            public_summary?: string;
            /** Format: int64 */
            retries?: number;
            run_id: string;
            started_at: string;
            status?: components["schemas"]["ExecutionStatus"];
            task_id: string;
            /** Format: int64 */
            tool_call_count?: number;
        };
        AgentExecutionsPageResponse: {
            items: components["schemas"]["AgentExecution"][];
            next_cursor?: string | null;
        };
        /** @enum {string} */
        ApplicationMethod: "email" | "web";
        /** @enum {string} */
        ApplicationOutcome: "confirmed" | "uncertain" | "not_submitted";
        /** @enum {string} */
        ApplicationSite: "greenhouse" | "topcv" | "linkedin";
        /** @enum {string} */
        ApplicationStatus: "prepared" | "approved" | "submitting" | "submitted" | "needs_review" | "unknown";
        ApproveApplicationRequestDto: {
            revision: string;
        };
        Artifact: {
            agent_execution_id?: string | null;
            content?: components["schemas"]["ArtifactContent"];
            created_at: string;
            evidence?: null | components["schemas"]["EvidenceProvenance"];
            evidence_ids?: string[];
            id: string;
            review_status?: components["schemas"]["ArtifactReviewStatus"];
            run_id: string;
            source_links?: components["schemas"]["SourceLink"][];
            surreal_record_id?: string | null;
            task_id?: string | null;
            title: string;
            type: components["schemas"]["ArtifactType"];
            /** Format: int64 */
            version?: number;
        };
        ArtifactContent: Record<string, never> | string;
        /** @enum {string} */
        ArtifactReviewStatus: "pending" | "approved" | "rejected" | "superseded";
        /** @enum {string} */
        ArtifactType: "research_report" | "finding" | "evidence" | "question_set" | "recommendation" | "validation_result" | "routing_decision";
        ArtifactsPageResponse: {
            items: components["schemas"]["Artifact"][];
            next_cursor?: string | null;
        };
        AuthResponseDto: {
            access_token: string;
            refresh_token: string;
            user: components["schemas"]["UserResponseDto"];
        };
        BlockApplicationRequestDto: {
            reason_code: components["schemas"]["BlockReasonCode"];
        };
        /** @enum {string} */
        BlockReasonCode: "missing_required_field" | "unsupported_form" | "login_required" | "captcha" | "form_changed";
        CandidateProfileDto: {
            excluded_keywords: string[];
            github_url?: string | null;
            linkedin_url?: string | null;
            location?: string | null;
            phone?: string | null;
            portfolio_url?: string | null;
            required_keywords: string[];
            target_locations: string[];
            target_role?: string | null;
        };
        ClaimPageResponseDto: {
            items: components["schemas"]["ClaimResponseDto"][];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
        };
        ClaimResponseDto: {
            claim_type: string;
            /** Format: float */
            confidence: number;
            evidence_snippet?: string | null;
            id: string;
            source_id: string;
            source_url?: string | null;
            statement: string;
            workspace_id: string;
        };
        CompanyDossierResponseDto: {
            architecture_notes?: string[] | null;
            business_model?: string | null;
            chapters?: components["schemas"]["DossierChapterResponseDto"][] | null;
            company_name: string;
            engineering_culture?: string[] | null;
            interview_process_notes?: string[] | null;
            operational_realities?: string[] | null;
            overview?: string | null;
            summary?: string | null;
            tech_stack?: components["schemas"]["CompanyTechStackItemDto"][] | null;
            workspace_id: string;
        };
        CompanyTechStackItemDto: {
            category: string;
            evidence_ids?: string[] | null;
            name: string;
            notes?: string | null;
            verified?: boolean | null;
        };
        CompleteResumeUploadResponseDto: {
            status: string;
            upload_id: string;
        };
        CreateResumeUploadRequestDto: {
            content_type: string;
            filename: string;
            /** Format: int64 */
            size_bytes: number;
        };
        CreateResumeUploadResponseDto: {
            /** Format: date-time */
            expires_at: string;
            upload_id: string;
            upload_url: string;
        };
        CreateSavedJobRequestDto: {
            application_url?: string | null;
            company_name?: string | null;
            contact_email?: string | null;
            job_description?: string | null;
            location?: string | null;
            role_title?: string | null;
            source_url: string;
        };
        CreateWorkspaceRequestDto: {
            company_name?: string | null;
            company_urls?: string[];
            jd_url?: string | null;
            job_description?: string | null;
            /** Format: int32 */
            prep_time_weeks?: number | null;
            prompt?: string | null;
            resume_text?: string | null;
            resume_upload_id?: string | null;
            role_title?: string | null;
            seniority?: null | components["schemas"]["SeniorityLevel"];
            /** Format: date-time */
            target_date?: string | null;
            workflow_mode?: string | null;
        };
        DailyTokenUsageDto: {
            /** @description Date of recorded usage in YYYY-MM-DD format */
            date: string;
            /** Format: int64 */
            input_tokens: number;
            /** Format: int64 */
            output_tokens: number;
            /** Format: int64 */
            request_count: number;
            /** Format: int64 */
            total_tokens: number;
        };
        DailyTokenUsageResponseDto: {
            /** @description Daily token usage items sorted in ascending chronological order */
            items: components["schemas"]["DailyTokenUsageDto"][];
            /** @description Aggregate totals over the 30-day analytics period */
            totals: components["schemas"]["TokenUsageTotalsDto"];
        };
        Delegation: {
            child_agent_id: string;
            child_execution_id: string;
            completed_at?: string | null;
            created_at: string;
            delegation_task_id: string;
            /** Format: int64 */
            depth?: number;
            error?: string | null;
            id: string;
            input_artifact_ids?: string[];
            objective: string;
            output_artifact_ids?: string[];
            parent_agent_id: string;
            parent_execution_id: string;
            reason: string;
            run_id: string;
            status?: components["schemas"]["DelegationStatus"];
        };
        /** @enum {string} */
        DelegationEdgeKind: "delegation";
        DelegationGraphEdge: {
            data: components["schemas"]["DelegationGraphEdgeData"];
            id: string;
            kind?: components["schemas"]["DelegationEdgeKind"];
            source: string;
            target: string;
        };
        DelegationGraphEdgeData: {
            child_agent_id: string;
            created_at: string;
            delegation_id: string;
            objective: string;
            parent_agent_id: string;
            status: components["schemas"]["DelegationStatus"];
        };
        DelegationGraphNode: {
            data: components["schemas"]["DelegationGraphNodeData"];
            id: string;
            label: string;
            type?: string;
        };
        DelegationGraphNodeData: {
            agent_id: string;
            status: components["schemas"]["ExecutionStatus"];
            task_id: string;
        };
        DelegationGraphResponse: {
            edges: components["schemas"]["DelegationGraphEdge"][];
            nodes: components["schemas"]["DelegationGraphNode"][];
        };
        /** @enum {string} */
        DelegationStatus: "requested" | "accepted" | "running" | "completed" | "failed" | "rejected";
        DelegationsPageResponse: {
            items: components["schemas"]["Delegation"][];
            next_cursor?: string | null;
        };
        /** @enum {string} */
        DependencyEdgeKind: "dependency";
        DiscoverModelsRequestDto: {
            api_key?: string | null;
            base_url?: string | null;
            provider_key: string;
        };
        DossierChapterResponseDto: {
            content_markdown: string;
            evidence_ids?: string[] | null;
            id: string;
            summary: string;
            title: string;
        };
        /** @enum {string} */
        ErrorCategory: "network" | "rate_limit" | "budget_exceeded" | "llm_error" | "validation_error" | "internal_error";
        EventsHistoryPageResponse: {
            events: components["schemas"]["ExecutionEvent"][];
            /** Format: int64 */
            last_seq?: number;
            /** Format: int64 */
            next_after_seq?: number | null;
        };
        EvidenceProvenance: {
            /** Format: double */
            confidence: number;
            retrieved_at?: string | null;
            snippet: string;
            source_url: string;
            title: string;
        };
        ExecutionBudgets: {
            /**
             * Format: int64
             * @default 25
             */
            external_requests: number;
            /**
             * Format: int64
             * @default 10
             */
            model_calls: number;
            /**
             * Format: int64
             * @default 50000
             */
            tokens_in: number;
            /**
             * Format: int64
             * @default 10000
             */
            tokens_out: number;
            /**
             * Format: int64
             * @default 20
             */
            tool_calls: number;
            /**
             * Format: double
             * @default 120000
             */
            wall_time_ms: number;
        };
        ExecutionBudgetsUsed: {
            /**
             * Format: int64
             * @default 0
             */
            external_requests: number;
            /**
             * Format: int64
             * @default 0
             */
            model_calls: number;
            /**
             * Format: int64
             * @default 0
             */
            tokens_in: number;
            /**
             * Format: int64
             * @default 0
             */
            tokens_out: number;
            /**
             * Format: int64
             * @default 0
             */
            tool_calls: number;
            /**
             * Format: double
             * @default 0
             */
            wall_time_ms: number;
        };
        ExecutionEvent: {
            correlation_id?: string | null;
            event_id: string;
            execution_id?: string | null;
            parent_execution_id?: string | null;
            payload: Record<string, never>;
            run_id: string;
            schema_version?: string;
            /** Format: int64 */
            seq: number;
            task_id?: string | null;
            tool_invocation_id?: string | null;
            trace_id?: string | null;
            ts: string;
            type: components["schemas"]["ExecutionEventType"];
        };
        /** @enum {string} */
        ExecutionEventType: "advisor.replan_requested" | "advisor.reviewed" | "agent.activity" | "agent.completed" | "agent.failed" | "agent.started" | "agent.model_usage" | "artifact.created" | "checkpoint.created" | "delegation.accepted" | "delegation.completed" | "delegation.failed" | "delegation.requested" | "delegation.started" | "evidence.saved" | "execution.resumed" | "finding.saved" | "plan.created" | "plan.revised" | "task.added" | "task.blocked" | "task.completed" | "task.failed" | "task.queued" | "task.removed" | "task.retrying" | "task.started" | "tool.completed" | "tool.failed" | "tool.started" | "worker.recovered" | "workflow.cancelled" | "workflow.completed" | "workflow.created" | "workflow.failed" | "workflow.retrying" | "workflow.started";
        ExecutionNote: {
            text: string;
            ts: string;
        };
        /** @enum {string} */
        ExecutionStatus: "pending" | "running" | "completed" | "failed" | "cancelled";
        GapEvidence: {
            importance: string;
            recommended_focus: string;
            requirement_quote: string;
            skill: string;
        };
        ImportJdUrlRequestDto: {
            custom_title?: string | null;
            url: string;
        };
        InterviewQuestion: {
            answer_outline: string[];
            category: components["schemas"]["QuestionCategory"];
            common_weaknesses: string[];
            /** Format: date-time */
            created_at: string;
            difficulty: components["schemas"]["QuestionDifficulty"];
            follow_up_questions: string[];
            id: string;
            interviewer_intent: string;
            question: string;
            skills_tested: string[];
            strong_answer_rubric: string[];
            workspace_id: components["schemas"]["WorkspaceId"];
        };
        InterviewQuestionPageResponseDto: {
            items: components["schemas"]["InterviewQuestion"][];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
        };
        JobApplicationPageResponseDto: {
            items: components["schemas"]["JobApplicationResponseDto"][];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
        };
        JobApplicationResponseDto: {
            application_method?: null | components["schemas"]["ApplicationMethod"];
            canonical_url: string;
            company_name: string;
            confirmation_url?: string | null;
            contact_email?: string | null;
            /** Format: date-time */
            created_at: string;
            id: string;
            job_description: string;
            prepared_fields: components["schemas"]["PreparedFieldsDto"];
            resume_filename: string;
            resume_upload_id: string;
            revision: string;
            role_title: string;
            site: components["schemas"]["ApplicationSite"];
            source_url: string;
            status: components["schemas"]["ApplicationStatus"];
            /** Format: date-time */
            updated_at: string;
            workspace_id?: string | null;
        };
        KnowledgeEdge: {
            relation: string;
            source: string;
            target: string;
        };
        KnowledgeGraphPageResponseDto: {
            edges: components["schemas"]["KnowledgeEdge"][];
            edges_done: boolean;
            next_edges_cursor?: string | null;
            next_nodes_cursor?: string | null;
            nodes: components["schemas"]["KnowledgeSkillNode"][];
            nodes_done: boolean;
        };
        KnowledgeQaRequestDto: {
            query: string;
        };
        KnowledgeSkillNode: {
            candidate_status: string;
            category: string;
            created_at?: string | null;
            description?: string | null;
            id: string;
            importance: string;
            name: string;
            slug: string;
            updated_at?: string | null;
        };
        LearningStatsDto: {
            /** Format: int64 */
            completed: number;
            /** Format: int64 */
            total: number;
        };
        LearningUnit: {
            chapters?: components["schemas"]["LessonChapter"][] | null;
            completed?: boolean;
            content_markdown: string;
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            deepened_at?: string | null;
            depth_tier?: string | null;
            diagram?: null | components["schemas"]["VisualDiagram"];
            /** Format: int32 */
            estimated_minutes: number;
            id: string;
            lesson_notes?: string | null;
            prerequisites: string[];
            skill: string;
            summary: string;
            title: string;
            video_resources?: unknown[] | null;
            video_title?: string | null;
            video_url?: string | null;
            workspace_id: components["schemas"]["WorkspaceId"];
        };
        LearningUnitPageResponseDto: {
            items: components["schemas"]["LearningUnit"][];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
        };
        LessonChapter: {
            completed?: boolean | null;
            content?: string | null;
            content_markdown?: string | null;
            /** Format: int32 */
            estimated_minutes?: number | null;
            focus_area?: string | null;
            id?: string | null;
            session_id?: string | null;
            summary?: string | null;
            timestamp: string;
            title: string;
        };
        LlmConfigItemDto: {
            base_url?: string | null;
            has_key: boolean;
            is_inherited: boolean;
            is_shared: boolean;
            masked_key?: string | null;
            model_chat?: string | null;
            model_embed?: string | null;
            model_search?: string | null;
            provider: string;
        };
        LogEntry: {
            attributes?: Record<string, never>;
            component?: string;
            /** Format: double */
            duration_ms?: number | null;
            error_category?: null | components["schemas"]["ErrorCategory"];
            execution_id?: string | null;
            id: string;
            message: string;
            run_id: string;
            /** Format: int64 */
            seq?: number | null;
            severity?: components["schemas"]["LogSeverity"];
            task_id?: string | null;
            tool_invocation_id?: string | null;
            trace_id?: string | null;
            ts: string;
        };
        /** @enum {string} */
        LogSeverity: "debug" | "info" | "warn" | "error";
        Login2faRequestDto: {
            code: string;
            temp_token: string;
        };
        LoginRequestDto: {
            email: string;
            password: string;
        };
        LoginResponseDto: {
            access_token?: string | null;
            refresh_token?: string | null;
            requires_2fa?: boolean;
            temp_token?: string | null;
            user?: null | components["schemas"]["UserResponseDto"];
        };
        LogsPageResponse: {
            items: components["schemas"]["LogEntry"][];
            next_cursor?: string | null;
        };
        MatchAnalysis: {
            gaps: components["schemas"]["GapEvidence"][];
            /** Format: float */
            overall_match_ratio: number;
            risks: string[];
            strengths: components["schemas"]["StrengthEvidence"][];
            wording_improvements: components["schemas"]["WordingImprovement"][];
            workspace_id: components["schemas"]["WorkspaceId"];
        };
        MessageResponseDto: {
            message: string;
        };
        MetricsSummaryResponseDto: {
            platform_token_totals?: null | components["schemas"]["TokenUsageTotalsDto"];
            service_metrics?: null | components["schemas"]["ServiceMetricsDto"];
            /** @description Token usage totals for the authenticated user */
            token_totals: components["schemas"]["TokenUsageTotalsDto"];
        };
        ModelRoutingConfigDto: {
            fallback?: null | components["schemas"]["ModelRoutingSlotDto"];
            primary: components["schemas"]["ModelRoutingSlotDto"];
        };
        ModelRoutingSlotDto: {
            model: string;
            provider_key: string;
            /** Format: float */
            temperature?: number | null;
        };
        OAuthExchangeRequestDto: {
            code: string;
        };
        OAuthExchangeResponseDto: {
            access_token?: string | null;
            linked_identity?: null | components["schemas"]["OAuthIdentityDto"];
            refresh_token?: string | null;
            requires_2fa?: boolean;
            temp_token?: string | null;
            user?: null | components["schemas"]["UserResponseDto"];
        };
        OAuthIdentityDto: {
            display_name?: string | null;
            email?: string | null;
            email_verified: boolean;
            id: string;
            /** Format: date-time */
            last_login_at: string;
            /** Format: date-time */
            linked_at: string;
            provider_key: string;
            subject: string;
        };
        OAuthLinkStartResponseDto: {
            authorization_url: string;
        };
        OAuthProviderAdminDto: {
            authorization_endpoint?: string | null;
            client_id: string;
            /** Format: date-time */
            created_at: string;
            email_claim?: string | null;
            email_endpoint?: string | null;
            email_verified_claim?: string | null;
            /** @description Never contains the client secret; only whether one is configured. */
            has_client_secret: boolean;
            is_enabled: boolean;
            issuer?: string | null;
            jwks_uri?: string | null;
            name: string;
            name_claim?: string | null;
            provider_key: string;
            provider_type: components["schemas"]["OAuthProviderType"];
            redirect_uri: string;
            scopes: string[];
            subject_claim?: string | null;
            token_endpoint?: string | null;
            /** Format: date-time */
            updated_at: string;
            userinfo_endpoint?: string | null;
        };
        OAuthProviderSummaryDto: {
            name: string;
            provider_key: string;
            provider_type: components["schemas"]["OAuthProviderType"];
        };
        /** @enum {string} */
        OAuthProviderType: "google" | "github" | "facebook" | "oidc" | "oauth2";
        /**
         * @description Admin provider update. Every field is optional: omitted fields preserve the
         *     stored value, while an explicit empty string clears an optional field.
         */
        OAuthProviderUpsertRequestDto: {
            authorization_endpoint?: string | null;
            client_id?: string | null;
            client_secret?: string | null;
            email_claim?: string | null;
            email_endpoint?: string | null;
            email_verified_claim?: string | null;
            is_enabled?: boolean | null;
            issuer?: string | null;
            jwks_uri?: string | null;
            name?: string | null;
            name_claim?: string | null;
            provider_type?: null | components["schemas"]["OAuthProviderType"];
            redirect_uri?: string | null;
            scopes?: string[] | null;
            subject_claim?: string | null;
            token_endpoint?: string | null;
            userinfo_endpoint?: string | null;
        };
        PatchWorkspaceObjectiveDto: {
            prompt: string;
        };
        /** @enum {string} */
        PipelinePhase: "preparing_input" | "analyzing_resume" | "reading_job_description" | "researching_company" | "researching_engineering_environment" | "extracting_role_requirements" | "mapping_resume_evidence" | "constructing_knowledge_graph" | "building_learning_plan" | "generating_lessons" | "building_interview_question_book" | "final_validation" | "ready" | "failed";
        PrepareApplicationRequestDto: {
            application_method?: null | components["schemas"]["ApplicationMethod"];
            company_name: string;
            contact_email?: string | null;
            job_description: string;
            resume_upload_id: string;
            role_title: string;
            site: components["schemas"]["ApplicationSite"];
            source_url: string;
        };
        PrepareSavedJobRequestDto: {
            application_method: components["schemas"]["ApplicationMethod"];
            contact_email?: string | null;
            resume_upload_id: string;
        };
        PreparedFieldsDto: {
            email: string;
            first_name: string;
            github_url?: string | null;
            last_name: string;
            linkedin_url?: string | null;
            location?: string | null;
            phone?: string | null;
            portfolio_url?: string | null;
        };
        ProviderStatusItemDto: {
            active_key_source: string;
            allowed_models: string[];
            base_url?: string | null;
            is_enabled: boolean;
            is_user_override: boolean;
            name: string;
            provider_key: string;
        };
        /** @enum {string} */
        QuestionCategory: "resume_deep_dive" | "project_deep_dive" | "technical_fundamentals" | "target_stack" | "system_design" | "debugging" | "behavioral";
        /** @enum {string} */
        QuestionDifficulty: "easy" | "medium" | "hard";
        QuestionStatsDto: {
            by_category: {
                [key: string]: number;
            };
            by_difficulty: {
                [key: string]: number;
            };
            /** Format: int64 */
            total: number;
        };
        ReconcileApplicationRequestDto: {
            submitted: boolean;
        };
        RefreshTokenRequestDto: {
            refresh_token?: string | null;
        };
        RegisterRequestDto: {
            email: string;
            name: string;
            password: string;
        };
        ResultApplicationRequestDto: {
            confirmation_url?: string | null;
            outcome: components["schemas"]["ApplicationOutcome"];
        };
        ResumeUploadItemDto: {
            /** Format: date-time */
            created_at: string;
            filename: string;
            /** Format: int64 */
            size_bytes: number;
            upload_id: string;
        };
        ResumeUploadPageResponseDto: {
            items: components["schemas"]["ResumeUploadItemDto"][];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
        };
        /** @enum {string} */
        RunStatus: "pending" | "running" | "completed" | "failed" | "cancelled";
        RunsPageResponse: {
            items: components["schemas"]["WorkflowRun"][];
            next_cursor?: string | null;
        };
        SavedJobResponseDto: {
            application_status?: null | components["schemas"]["ApplicationStatus"];
            application_url?: string | null;
            canonical_url: string;
            company_name?: string | null;
            contact_email?: string | null;
            /** Format: date-time */
            created_at: string;
            id: string;
            job_application_id?: string | null;
            job_description?: string | null;
            location?: string | null;
            role_title?: string | null;
            source_site: string;
            source_url: string;
            status: components["schemas"]["SavedJobStatus"];
            /** Format: date-time */
            updated_at: string;
            workspace_status?: null | components["schemas"]["WorkspaceStatus"];
        };
        /** @enum {string} */
        SavedJobStatus: "awaiting_approval" | "approved" | "dismissed";
        SavedJobsPageResponseDto: {
            items: components["schemas"]["SavedJobResponseDto"][];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
        };
        /** @enum {string} */
        SeniorityLevel: "junior" | "mid" | "senior" | "staff" | "principal" | "lead";
        ServiceMetricsDto: {
            /**
             * Format: double
             * @description Average HTTP requests per second over the last 60 seconds
             */
            requests_per_second: number;
            /**
             * Format: double
             * @description Percentage of successful HTTP requests (status < 500) over the last 5 minutes (0.0 to 100.0)
             */
            success_rate_percent: number;
        };
        SessionId: string;
        SourceCitationResponseDto: {
            /** Format: float */
            confidence: number;
            domain: string;
            id: string;
            retrieved_at: string;
            snippet: string;
            source_type: string;
            source_url: string;
            title: string;
            workspace_id: string;
        };
        SourceLink: {
            title: string;
            url: string;
        };
        SourcePageResponseDto: {
            items: components["schemas"]["SourceCitationResponseDto"][];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
        };
        StrengthEvidence: {
            evidence_quote: string;
            relevance: string;
            skill: string;
        };
        TaskGraphEdge: {
            id: string;
            kind?: components["schemas"]["DependencyEdgeKind"];
            source: string;
            target: string;
        };
        TaskGraphNode: {
            data: components["schemas"]["TaskGraphNodeData"];
            id: string;
            label: string;
            type?: string;
        };
        TaskGraphNodeData: {
            /** Format: int64 */
            added_in_revision: number;
            assigned_agent: string;
            /** Format: int64 */
            attempt: number;
            execution_ids?: string[];
            group?: string;
            required: boolean;
            status: components["schemas"]["TaskStatus"];
            /** Format: int64 */
            superseded_in_revision?: number | null;
            task_type: string;
        };
        TaskGraphResponse: {
            edges: components["schemas"]["TaskGraphEdge"][];
            nodes: components["schemas"]["TaskGraphNode"][];
        };
        /** @enum {string} */
        TaskStatus: "pending" | "queued" | "running" | "completed" | "failed" | "timeout" | "retrying" | "blocked" | "cancelled" | "skipped";
        TokenResponseDto: {
            access_token: string;
            refresh_token: string;
        };
        TokenUsageCursorDto: {
            before_event_id: string;
            before_timestamp: string;
        };
        TokenUsageResponseDto: {
            items: components["schemas"]["TokenUsageRowDto"][];
            next_cursor?: null | components["schemas"]["TokenUsageCursorDto"];
            /** @description Scope-wide token totals across all requests in the user or platform scope (independent of page cursor or filters) */
            totals: components["schemas"]["TokenUsageTotalsDto"];
        };
        TokenUsageRowDto: {
            agent_id: string;
            execution_id?: string | null;
            id: string;
            /** Format: int64 */
            input_tokens: number;
            model_name: string;
            model_provider: string;
            /** Format: int64 */
            output_tokens: number;
            run_id: string;
            timestamp: string;
            /** Format: int64 */
            total_tokens: number;
            user_id?: string | null;
        };
        TokenUsageTotalsDto: {
            /**
             * Format: int64
             * @description Scope-wide total input tokens
             */
            input_tokens: number;
            /**
             * Format: int64
             * @description Scope-wide total output tokens
             */
            output_tokens: number;
            /**
             * Format: int64
             * @description Scope-wide total count of model usage requests
             */
            request_count: number;
            /**
             * Format: int64
             * @description Scope-wide total tokens (input + output)
             */
            total_tokens: number;
        };
        ToolInvocation: {
            completed_at?: string | null;
            /** Format: double */
            duration_ms?: number;
            error?: string | null;
            execution_id: string;
            id: string;
            output_ref?: string | null;
            output_summary?: string;
            sanitized_input?: Record<string, never>;
            started_at: string;
            status?: components["schemas"]["ToolStatus"];
            tool_name: string;
        };
        ToolInvocationsPageResponse: {
            items: components["schemas"]["ToolInvocation"][];
            next_cursor?: string | null;
        };
        ToolOutputResponse: {
            content: string;
            has_more: boolean;
            /** Format: int64 */
            limit: number;
            /** Format: int64 */
            offset: number;
            tool_invocation_id: string;
            /** Format: int64 */
            total_bytes: number;
        };
        /** @enum {string} */
        ToolStatus: "pending" | "running" | "completed" | "failed";
        TotpSetupResponseDto: {
            otpauth_url: string;
            qr_code_data_url: string;
            secret: string;
        };
        TriggerWorkflowRunRequestDto: {
            workflow_id: string;
            workspace_id: string;
        };
        UpdateAdminUserRequestDto: {
            role?: string | null;
            status?: string | null;
        };
        UpdateCandidateProfileRequestDto: {
            excluded_keywords: string[];
            github_url?: string | null;
            linkedin_url?: string | null;
            location?: string | null;
            phone?: string | null;
            portfolio_url?: string | null;
            required_keywords: string[];
            target_locations: string[];
            target_role?: string | null;
        };
        UpdateUserRoutingRequestDto: {
            slots: {
                [key: string]: components["schemas"]["ModelRoutingConfigDto"];
            };
        };
        UpsertAdminProviderRequestDto: {
            allowed_models?: string[] | null;
            api_key?: string | null;
            base_url?: string | null;
            is_enabled?: boolean | null;
            name?: string | null;
            provider_key: string;
        };
        UpsertLlmConfigRequestDto: {
            api_key?: string | null;
            base_url?: string | null;
            is_shared?: boolean | null;
            model_chat?: string | null;
            model_embed?: string | null;
            model_search?: string | null;
            provider: string;
        };
        UpsertUserProviderRequestDto: {
            api_key?: string | null;
            base_url?: string | null;
            provider_key: string;
        };
        User: {
            /** Format: date-time */
            created_at: string;
            email: string;
            id: components["schemas"]["UserId"];
            name: string;
            role: components["schemas"]["UserRole"];
            status: components["schemas"]["UserStatus"];
            totp_enabled: boolean;
            /** Format: date-time */
            updated_at: string;
        };
        UserId: string;
        UserProfileResponseDto: {
            email: string;
            id: string;
            name: string;
            role: components["schemas"]["UserRole"];
        };
        UserResponseDto: {
            /** Format: date-time */
            created_at: string;
            email: string;
            id: string;
            name: string;
            role: components["schemas"]["UserRole"];
            status: components["schemas"]["UserStatus"];
            totp_enabled: boolean;
            /** Format: date-time */
            updated_at: string;
        };
        /** @enum {string} */
        UserRole: "admin" | "member";
        UserRoutingResponseDto: {
            slots: {
                [key: string]: components["schemas"]["ModelRoutingConfigDto"];
            };
        };
        /** @enum {string} */
        UserStatus: "active" | "suspended";
        VerifyTotpRequestDto: {
            code: string;
        };
        VisualDiagram: {
            caption: string;
            data: unknown;
            type: string;
        };
        WordingImprovement: {
            original_text: string;
            rationale: string;
            suggested_revision: string;
        };
        WorkflowDefinition: {
            /** Format: int64 */
            default_max_retries?: number;
            description: string;
            id: string;
            name: string;
            supported_agents?: string[];
            type: components["schemas"]["WorkflowType"];
            version?: string;
        };
        WorkflowProgress: {
            /**
             * Format: int64
             * @default 0
             */
            blocked: number;
            /**
             * Format: int64
             * @default 0
             */
            cancelled: number;
            /**
             * Format: int64
             * @default 0
             */
            completed: number;
            /** @default false */
            estimate: boolean;
            /**
             * Format: int64
             * @default 0
             */
            failed: number;
            /**
             * Format: int64
             * @default 0
             */
            pending: number;
            /**
             * Format: int64
             * @default null
             */
            percentage: number | null;
            /**
             * Format: int64
             * @default null
             */
            phase_count: number | null;
            /**
             * Format: int64
             * @default null
             */
            phase_index: number | null;
            /**
             * Format: int64
             * @default 0
             */
            queued: number;
            /**
             * Format: int64
             * @default 0
             */
            retrying: number;
            /**
             * Format: int64
             * @default 0
             */
            running: number;
            /**
             * Format: int64
             * @default 0
             */
            skipped: number;
            /**
             * Format: int64
             * @default 0
             */
            total_tasks: number;
        };
        WorkflowRetryingPayload: {
            /** Format: int64 */
            attempt: number;
            /** Format: int64 */
            delay_ms: number;
            error_category: string;
            /** Format: int64 */
            next_attempt: number;
        };
        WorkflowRun: {
            completed_at?: string | null;
            created_at: string;
            current_phase?: string;
            degraded?: boolean;
            degraded_reasons?: string[];
            /** Format: double */
            duration_ms?: number | null;
            error_message?: string | null;
            final_revision_target?: string | null;
            /** Format: int64 */
            final_revisions_used?: number;
            id: string;
            /** Format: int64 */
            last_seq?: number;
            /** Format: int64 */
            plan_revision?: number;
            progress?: components["schemas"]["WorkflowProgress"];
            started_at?: string | null;
            status: components["schemas"]["RunStatus"];
            type: components["schemas"]["WorkflowType"];
            updated_at: string;
            user_id: string;
            workflow_id: string;
            workflow_name: string;
            workspace_id: string;
        };
        WorkflowTask: {
            /** Format: int64 */
            added_in_revision?: number;
            assigned_agent: string;
            /** Format: int64 */
            attempt?: number;
            created_at: string;
            dependencies?: string[];
            error?: string | null;
            execution_ids?: string[];
            id: string;
            input_data?: Record<string, never>;
            name: string;
            output_data?: Record<string, never>;
            required?: boolean;
            run_id: string;
            status?: components["schemas"]["TaskStatus"];
            /** Format: int64 */
            superseded_in_revision?: number | null;
            task_type: string;
            updated_at: string;
        };
        /** @enum {string} */
        WorkflowType: "static" | "dynamic" | "hybrid";
        Workspace: {
            company_name: string;
            /** Format: date-time */
            created_at: string;
            current_objective?: string | null;
            current_phase: components["schemas"]["PipelinePhase"];
            id: components["schemas"]["WorkspaceId"];
            /** Format: int32 */
            prep_time_weeks?: number | null;
            /** Format: int32 */
            progress_percent: number;
            role_title: string;
            seniority?: null | components["schemas"]["SeniorityLevel"];
            status: components["schemas"]["WorkspaceStatus"];
            /** Format: date-time */
            target_date?: string | null;
            /** Format: date-time */
            updated_at: string;
            user_id: components["schemas"]["UserId"];
            user_prompt?: string | null;
            workflow_mode: string;
        };
        WorkspaceChatCitationDto: {
            id: string;
            snippet: string;
            title: string;
        };
        WorkspaceChatRequestDto: {
            history?: components["schemas"]["WorkspaceChatTurnDto"][];
            lesson_id?: string | null;
            message: string;
            mode?: string | null;
            model?: string | null;
            provider_key?: string | null;
            section_context?: string | null;
            session_title?: string | null;
        };
        WorkspaceChatResponseDto: {
            citations?: components["schemas"]["WorkspaceChatCitationDto"][];
            model_used?: string;
            provider_used?: string;
            reply: string;
            tool_events?: string[];
            videos?: components["schemas"]["WorkspaceChatVideoDto"][];
        };
        WorkspaceChatTurnDto: {
            content: string;
            role: string;
        };
        WorkspaceChatVideoDto: {
            channel: string;
            duration: string;
            title: string;
            url: string;
            video_id: string;
        };
        WorkspaceId: string;
        WorkspacePageResponseDto: {
            items: components["schemas"]["WorkspaceResponseDto"][];
            next_cursor?: string | null;
            /** Format: int64 */
            total_count: number;
        };
        WorkspaceProgressEventDto: {
            message: string;
            /** Format: int32 */
            percent: number;
            phase: components["schemas"]["PipelinePhase"];
            /** Format: date-time */
            timestamp: string;
            workspace_id: string;
        };
        WorkspaceResponseDto: {
            company_name: string;
            /** Format: date-time */
            created_at: string;
            current_objective?: string | null;
            current_phase: components["schemas"]["PipelinePhase"];
            id: string;
            /** Format: int32 */
            progress_percent: number;
            role_title: string;
            seniority?: null | components["schemas"]["SeniorityLevel"];
            status: components["schemas"]["WorkspaceStatus"];
            /** Format: date-time */
            updated_at: string;
            user_id: string;
            user_prompt?: string | null;
            workflow_mode?: string | null;
        };
        WorkspaceStatsDto: {
            by_status: {
                [key: string]: number;
            };
            /** Format: int64 */
            total: number;
        };
        /** @enum {string} */
        WorkspaceStatus: "pending" | "processing" | "ready" | "failed";
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    admin_daily_token_usage: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Daily token usage analytics for the last 30 days across all users */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DailyTokenUsageResponseDto"];
                };
            };
            /** @description Administrator privileges required */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    admin_list_providers: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Configured OAuth providers (secrets redacted) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OAuthProviderAdminDto"][];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    admin_upsert_provider: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description OAuth provider key */
                provider_key: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OAuthProviderUpsertRequestDto"];
            };
        };
        responses: {
            /** @description OAuth provider saved; omitted fields preserved */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OAuthProviderAdminDto"];
                };
            };
            /** @description Validation error */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    admin_delete_provider: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description OAuth provider key */
                provider_key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description OAuth provider deleted */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Provider not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_pipelines: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminPipelineListResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_pipeline_logs: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
            };
            header?: never;
            path: {
                workspace_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminPipelineLogsResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_admin_providers: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Admin platform providers list */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminProviderDto"][];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    upsert_admin_provider: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpsertAdminProviderRequestDto"];
            };
        };
        responses: {
            /** @description Admin platform provider updated */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_admin_settings: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Admin dynamic system settings */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    update_admin_settings: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": unknown;
            };
        };
        responses: {
            /** @description Admin settings updated */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    admin_token_usage: {
        parameters: {
            query?: {
                before_timestamp?: string;
                before_event_id?: string;
                limit?: number;
                q?: string;
                search?: string;
                provider?: string;
                model_provider?: string;
                agent?: string;
                agent_id?: string;
                from?: string;
                from_date?: string;
                start_date?: string;
                to?: string;
                to_date?: string;
                end_date?: string;
                user_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Token usage across all users */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TokenUsageResponseDto"];
                };
            };
            /** @description Administrator privileges required */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_admin_users: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description List of platform users for admins */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUserListResponseDto"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    update_admin_user: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateAdminUserRequestDto"];
            };
        };
        responses: {
            /** @description Updated user record */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUserSummaryDto"];
                };
            };
            /** @description Validation error */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description User not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    user_daily_token_usage: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Daily token usage analytics for the last 30 days for authenticated user */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DailyTokenUsageResponseDto"];
                };
            };
            /** @description Unauthenticated */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_applications: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
                /** @description Exact canonical URL filter used for duplicate lookup. */
                canonical_url?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationPageResponseDto"];
                };
            };
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    prepare_application: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PrepareApplicationRequestDto"];
            };
        };
        responses: {
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_application: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    approve_application: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ApproveApplicationRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    block_application: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BlockApplicationRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    reprepare_application: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PrepareApplicationRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
        };
    };
    reconcile_application: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReconcileApplicationRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    record_result: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResultApplicationRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    start_application: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    disable_2fa: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VerifyTotpRequestDto"];
            };
        };
        responses: {
            /** @description Disable 2FA */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponseDto"];
                };
            };
            /** @description Invalid code */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    setup_2fa: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Initiate 2FA setup and get QR code */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TotpSetupResponseDto"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    verify_2fa: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VerifyTotpRequestDto"];
            };
        };
        responses: {
            /** @description Verify code and activate 2FA */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponseDto"];
                };
            };
            /** @description Invalid code */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    login: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequestDto"];
            };
        };
        responses: {
            /** @description Login response or 2FA challenge */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginResponseDto"];
                };
            };
            /** @description Invalid credentials or account suspended */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    login_2fa: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Login2faRequestDto"];
            };
        };
        responses: {
            /** @description Authenticated with 2FA */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthResponseDto"];
                };
            };
            /** @description Invalid or expired 2FA code */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    logout: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Logged out successfully */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MessageResponseDto"];
                };
            };
        };
    };
    logout_all: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Logged out from all sessions */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MessageResponseDto"];
                };
            };
        };
    };
    me: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Current authenticated user profile */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponseDto"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_accounts: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Linked external identities */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OAuthIdentityDto"][];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    unlink_account: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Linked identity id */
                identity_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Identity unlinked */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Identity not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Cannot remove the last usable sign-in method */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    authorize_login: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description OAuth provider key */
                provider_key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Redirect to the identity provider */
            303: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unknown or disabled provider */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    oauth_callback: {
        parameters: {
            query?: {
                code?: string;
                state?: string;
                error?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Redirect to the web BFF with a one-use exchange code or stable error code */
            303: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Invalid callback state */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    exchange_handoff: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OAuthExchangeRequestDto"];
            };
        };
        responses: {
            /** @description Exchanged one-use OAuth handoff */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OAuthExchangeResponseDto"];
                };
            };
            /** @description Invalid, expired, or reused exchange code */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    authorize_link: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description OAuth provider key */
                provider_key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Provider authorization URL for explicit linking */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OAuthLinkStartResponseDto"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_providers: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Enabled OAuth providers */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OAuthProviderSummaryDto"][];
                };
            };
        };
    };
    refresh: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": null | components["schemas"]["RefreshTokenRequestDto"];
            };
        };
        responses: {
            /** @description Token refreshed */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TokenResponseDto"];
                };
            };
            /** @description Invalid or expired refresh token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    register: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RegisterRequestDto"];
            };
        };
        responses: {
            /** @description Registration successful */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthResponseDto"];
                };
            };
            /** @description Validation error */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Email already registered */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_candidate_profile: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateProfileDto"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    update_candidate_profile: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateCandidateProfileRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateProfileDto"];
                };
            };
            /** @description Invalid profile */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_tutor_providers: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_tutor_provider_models: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                provider_key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    metrics_summary: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Aggregated token and service metrics summary */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MetricsSummaryResponseDto"];
                };
            };
            /** @description Unauthenticated */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_resume_uploads: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description List completed CV uploads */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResumeUploadPageResponseDto"];
                };
            };
            /** @description Invalid pagination query */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    create_resume_upload: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateResumeUploadRequestDto"];
            };
        };
        responses: {
            /** @description Upload initiated */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CreateResumeUploadResponseDto"];
                };
            };
            /** @description Invalid request payload */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Storage failure */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    delete_resume_upload: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                upload_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description CV deleted */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Upload not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description CV is referenced by a workspace or application */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    complete_resume_upload: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Upload ID */
                upload_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Upload completed */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompleteResumeUploadResponseDto"];
                };
            };
            /** @description Invalid object or validation failed */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Forbidden: not the owner */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Upload record not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Upload conflict or missing staging object */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Storage failure */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    download_resume_upload: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                upload_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Download PDF */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/pdf": unknown;
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Upload not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_saved_jobs: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedJobsPageResponseDto"];
                };
            };
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    create_saved_job: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateSavedJobRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedJobResponseDto"];
                };
            };
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedJobResponseDto"];
                };
            };
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    approve_saved_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedJobResponseDto"];
                };
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    dismiss_saved_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedJobResponseDto"];
                };
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    prepare_saved_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PrepareSavedJobRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobApplicationResponseDto"];
                };
            };
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_llm_settings: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description List of configured LLM providers */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LlmConfigItemDto"][];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    upsert_llm_setting: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpsertLlmConfigRequestDto"];
            };
        };
        responses: {
            /** @description LLM provider settings updated */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LlmConfigItemDto"];
                };
            };
            /** @description Invalid payload */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Forbidden to share configuration */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    discover_models: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DiscoverModelsRequestDto"];
            };
        };
        responses: {
            /** @description Discovered models list */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_combined_providers: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Combined LLM provider list with active key source */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProviderStatusItemDto"][];
                };
            };
        };
    };
    upsert_user_provider: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpsertUserProviderRequestDto"];
            };
        };
        responses: {
            /** @description User BYOK provider credentials updated */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    delete_user_provider: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                provider_key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description User provider override reverted to admin */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_user_routing: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description User model routing matrix */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserRoutingResponseDto"];
                };
            };
        };
    };
    update_user_routing: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UpdateUserRoutingRequestDto"];
            };
        };
        responses: {
            /** @description Model routing matrix updated */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    delete_llm_setting: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                provider: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description LLM provider setting removed */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_profile: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Current user profile with role */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserProfileResponseDto"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    user_token_usage: {
        parameters: {
            query?: {
                before_timestamp?: string;
                before_event_id?: string;
                limit?: number;
                q?: string;
                search?: string;
                provider?: string;
                model_provider?: string;
                agent?: string;
                agent_id?: string;
                from?: string;
                from_date?: string;
                start_date?: string;
                to?: string;
                to_date?: string;
                end_date?: string;
                user_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Token usage for the authenticated user */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TokenUsageResponseDto"];
                };
            };
            /** @description Unauthenticated */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_workflows: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Workflow definitions */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkflowDefinition"][];
                };
            };
            /** @description Unauthenticated */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_workflow_runs: {
        parameters: {
            query?: {
                workspace_id?: string;
                status?: string;
                type?: components["schemas"]["WorkflowType"];
                limit?: number;
                cursor?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Page of the caller's workflow runs */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunsPageResponse"];
                };
            };
            /** @description Invalid cursor or limit */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthenticated */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description workspace_id not owned by caller */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description workspace_id not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    trigger_workflow_run: {
        parameters: {
            query?: never;
            header?: {
                /** @description Forwarded to intelligence to dedupe retries */
                "Idempotency-Key"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TriggerWorkflowRunRequestDto"];
            };
        };
        responses: {
            /** @description Workflow run created */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkflowRun"];
                };
            };
            /** @description Unknown workflow_id */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unauthenticated */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Workspace not owned by caller */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Workspace not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Idempotency-Key reused with a different request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Invalid body (including unknown fields such as user_id) */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence error or contract mismatch */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Workflow run snapshot */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkflowRun"];
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    delete_workflow_run: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Run deleted */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Unknown run or not owned by caller; nothing is forwarded upstream */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_workflow_run_agents: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Agent executions in this run */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentExecutionsPageResponse"];
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_agent: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Agent execution details */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentExecution"];
                };
            };
            /** @description Unknown run/execution or run not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_workflow_run_agent_tools: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path: {
                run_id: string;
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Tool invocations for this agent execution */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolInvocationsPageResponse"];
                };
            };
            /** @description Unknown run/execution or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_artifacts: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Artifacts produced by this run */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ArtifactsPageResponse"];
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    cancel_workflow_run: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Run after cancellation (idempotent) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkflowRun"];
                };
            };
            /** @description Unknown run or not owned by caller; nothing is forwarded upstream */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_delegations: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Delegations in this run */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DelegationsPageResponse"];
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_delegation_graph: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Agent delegation graph */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DelegationGraphResponse"];
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    workflow_run_events: {
        parameters: {
            query?: {
                after_seq?: number;
            };
            header?: {
                /** @description Resume cursor, used only when after_seq is absent */
                "Last-Event-ID"?: string | null;
            };
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description text/event-stream of ExecutionEvent frames (id: seq, event: type, data: ExecutionEvent JSON) */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": unknown;
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_events_history: {
        parameters: {
            query?: {
                after_seq?: number;
                limit?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Historical execution events */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EventsHistoryPageResponse"];
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_graph: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Task dependency graph */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskGraphResponse"];
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_logs: {
        parameters: {
            query?: {
                cursor?: string;
                limit?: number;
                severity?: string;
                task_id?: string;
                execution_id?: string;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Page of execution logs */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LogsPageResponse"];
                };
            };
            /** @description Unknown run or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_task: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Task details */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkflowTask"];
                };
            };
            /** @description Unknown run/task or run not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workflow_run_tool_output: {
        parameters: {
            query?: {
                offset?: number;
                limit?: number;
            };
            header?: never;
            path: {
                run_id: string;
                tool_invocation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Chunked tool invocation output */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolOutputResponse"];
                };
            };
            /** @description Unknown run/tool or not owned by caller */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Intelligence response did not match contract */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_workspaces: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
                status?: components["schemas"]["WorkspaceStatus"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description List workspaces */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspacePageResponseDto"];
                };
            };
        };
    };
    create_workspace: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateWorkspaceRequestDto"];
            };
        };
        responses: {
            /** @description Workspace created */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceResponseDto"];
                };
            };
            /** @description Invalid payload */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_stats: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceStatsDto"];
                };
            };
        };
    };
    get_workspace: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Workspace details */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceResponseDto"];
                };
            };
            /** @description Workspace not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    workspace_tutor_chat: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WorkspaceChatRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_claims: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ClaimPageResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_company: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompanyDossierResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    workspace_events: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Server-sent workspace progress events */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    import_job_description_url: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ImportJdUrlRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_knowledge: {
        parameters: {
            query?: {
                limit?: number;
                nodes_cursor?: string;
                edges_cursor?: string;
                nodes_done?: boolean;
                edges_done?: boolean;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["KnowledgeGraphPageResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_learning: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LearningUnitPageResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_learning_stats: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LearningStatsDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_learning_unit: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
                lesson_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LearningUnit"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    deepen_workspace_learning_unit: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
                lesson_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_learning_session: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
                lesson_id: string;
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Single learning session detail */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Learning session not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    toggle_learning_session_completed: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
                lesson_id: string;
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Learning session completion toggled */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Learning session not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    toggle_learning_unit_completed: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
                lesson_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Learning unit completion toggled */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Learning unit not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_match: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    update_workspace_objective: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PatchWorkspaceObjectiveDto"];
            };
        };
        responses: {
            /** @description Workspace objective updated and resume-plan triggered */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Workspace not found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    ask_workspace_knowledge_qa: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KnowledgeQaRequestDto"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_questions: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InterviewQuestionPageResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_question_stats: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuestionStatsDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_question: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
                question_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InterviewQuestion"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_role: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_sources: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string;
                q?: string;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourcePageResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_workspace_source: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceCitationResponseDto"];
                };
            };
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    prometheus_metrics: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Prometheus exposition metrics */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": unknown;
                };
            };
            /** @description Unauthorized or Prometheus metrics disabled */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
}
