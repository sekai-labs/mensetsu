DEFINE TABLE OVERWRITE learning_session SCHEMAFULL;
DEFINE FIELD OVERWRITE workspace_id ON TABLE learning_session TYPE record<workspace>;
DEFINE FIELD OVERWRITE learning_unit_id ON TABLE learning_session TYPE record<learning_unit>;
DEFINE FIELD OVERWRITE session_key ON TABLE learning_session TYPE string;
DEFINE FIELD OVERWRITE title ON TABLE learning_session TYPE string;
DEFINE FIELD OVERWRITE focus_area ON TABLE learning_session TYPE option<string>;
DEFINE FIELD OVERWRITE summary ON TABLE learning_session TYPE option<string>;
DEFINE FIELD OVERWRITE content_markdown ON TABLE learning_session TYPE string;
DEFINE FIELD OVERWRITE estimated_minutes ON TABLE learning_session TYPE int DEFAULT 15;
DEFINE FIELD OVERWRITE duration_label ON TABLE learning_session TYPE option<string>;
DEFINE FIELD OVERWRITE completed ON TABLE learning_session TYPE bool DEFAULT false;
DEFINE FIELD OVERWRITE created_at ON TABLE learning_session TYPE datetime DEFAULT time::now();
DEFINE FIELD OVERWRITE updated_at ON TABLE learning_session TYPE datetime DEFAULT time::now();

DEFINE INDEX IF NOT EXISTS idx_ls_unit_created ON TABLE learning_session COLUMNS learning_unit_id, created_at;
DEFINE INDEX IF NOT EXISTS idx_ls_ws ON TABLE learning_session COLUMNS workspace_id;
DEFINE INDEX IF NOT EXISTS idx_ls_unit_key ON TABLE learning_session COLUMNS learning_unit_id, session_key UNIQUE;
DEFINE INDEX IF NOT EXISTS idx_ls_ws_completed ON TABLE learning_session COLUMNS workspace_id, completed;
