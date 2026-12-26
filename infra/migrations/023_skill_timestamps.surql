DEFINE FIELD OVERWRITE created_at ON TABLE skill TYPE option<datetime> DEFAULT time::now();
DEFINE FIELD OVERWRITE updated_at ON TABLE skill TYPE option<datetime> DEFAULT time::now();
