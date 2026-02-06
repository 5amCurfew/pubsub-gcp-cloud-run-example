project = "<PROJECT_ID>"
env = "dev"

//////////////////////////////////////////////////////////////////////
// Cloud Functions includes monitoring of
//      * Error Threshold: error_threshold field
//      * Processed Elements Threshold: process_elements_threshold field in seconds
//////////////////////////////////////////////////////////////////////
cloud_functions = {
    "realtime-segment-server-side": {
        "team" : "Martech"
        "display_name": "SSE Segment"
        "function_name": "sse-segment"
        "project_id": "<PROJECT_ID>"
        "error_threshold": 10
        "documentation": "Main Contact: Martech"
        "watermark_threshold": 10800
        "notification_channel": "martech"
        "priority" : "P1",
        "process_elements_threshold": 10800,
    }
}