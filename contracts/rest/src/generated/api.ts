export interface paths {
    "/api/v1/admin/analytics/tokens/daily": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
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
        put: operations["admin_upsert_provider"];
        post?: never;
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
        get: operations["list_admin_providers"];
        put?: never;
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
        get: operations["get_admin_settings"];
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
        get: operations["admin_token_usage"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analytics/tokens/daily": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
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
        get: operations["list_applications"];
        put?: never;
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
        get: operations["get_candidate_profile"];
        put: operations["update_candidate_profile"];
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
        get: operations["list_resume_uploads"];
        put?: never;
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
        get: operations["list_saved_jobs"];
        put?: never;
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
        get: operations["get_llm_settings"];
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
        get: operations["get_combined_providers"];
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
        get: operations["get_user_routing"];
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
        get: operations["list_workflow_runs"];
        put?: never;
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
        get: operations["get_workflow_run"];
        put?: never;
        post?: never;
        delete?: never;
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
        get: operations["list_workspaces"];
        put?: never;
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
        get: operations["get_workspace"];
        put?: never;
        post?: never;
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
        get: operations["get_workspace_learning_unit"];
        put?: never;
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
        get: operations["get_workspace_match"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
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
            id: string;
            importance: string;
            name: string;
            slug: string;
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
            diagram?: null | components["schemas"]["VisualDiagram"];
            /** Format: int32 */
            estimated_minutes: number;
            id: string;
            prerequisites: string[];
            skill: string;
            summary: string;
            title: string;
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
            content?: string | null;
            focus_area?: string | null;
            id?: string | null;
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
        TaskStatus: "pending" | "queued" | "running" | "completed" | "failed" | "retrying" | "blocked" | "cancelled" | "skipped";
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
