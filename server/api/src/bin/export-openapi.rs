use std::fs;
use utoipa::OpenApi;

/// Recursively rebuilds a JSON value with object keys sorted lexicographically.
///
/// Used to produce byte-stable OpenAPI output so regenerating the spec yields no
/// spurious diffs.
///
/// # Arguments
/// - `value`: JSON value to sort.
///
/// # Returns
/// A new value with every object's keys ordered and nested values sorted; scalars
/// are cloned unchanged.
fn sort_json(value: &serde_json::Value) -> serde_json::Value {
    match value {
        serde_json::Value::Object(map) => {
            let mut entries: Vec<(&String, &serde_json::Value)> = map.iter().collect();
            entries.sort_by_key(|(k, _)| *k);
            let sorted_map: serde_json::Map<String, serde_json::Value> = entries
                .into_iter()
                .map(|(k, v)| (k.clone(), sort_json(v)))
                .collect();
            serde_json::Value::Object(sorted_map)
        }
        serde_json::Value::Array(arr) => {
            serde_json::Value::Array(arr.iter().map(sort_json).collect())
        }
        _ => value.clone(),
    }
}

/// Generates the OpenAPI document from the router's `ApiDoc`, sorts it, and writes
/// it to `contracts/rest/openapi.json` at the repository root.
///
/// Intended to be run as a maintenance binary; panics rather than returning errors
/// if serialization, directory creation, or file writing fails.
fn main() {
    let openapi = mensetsu_api::interfaces::http::ApiDoc::openapi();
    let val = serde_json::to_value(&openapi).expect("Failed to convert OpenAPI spec to JSON Value");
    let sorted_val = sort_json(&val);
    let mut json =
        serde_json::to_string_pretty(&sorted_val).expect("Failed to serialize OpenAPI spec");
    json.push('\n');

    let repo_root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .unwrap()
        .parent()
        .unwrap();
    let rest_contracts_dir = repo_root.join("contracts").join("rest");
    fs::create_dir_all(&rest_contracts_dir).expect("Failed to create contracts/rest dir");
    let out_path = rest_contracts_dir.join("openapi.json");
    fs::write(&out_path, &json).expect("Failed to write contracts/rest/openapi.json");
    println!(
        "Exported deterministic OpenAPI spec to {}",
        out_path.display()
    );
}
