DEFINE FIELD OVERWRITE video_resources ON TABLE learning_unit TYPE option<array<object>>;
DEFINE FIELD OVERWRITE video_resources.* ON TABLE learning_unit TYPE any;
DEFINE FIELD OVERWRITE lesson_notes ON TABLE learning_unit TYPE option<string>;
DEFINE FIELD OVERWRITE deepened_at ON TABLE learning_unit TYPE option<datetime>;
DEFINE FIELD OVERWRITE depth_tier ON TABLE learning_unit TYPE option<string>;
