# KQL troubleshooting queries

Application Insights resource tables use `requests`, `exceptions`, `traces`, and `dependencies`.
Workspace context commonly uses `AppRequests`, `AppExceptions`, `AppTraces`, and
`AppDependencies`. Ingestion can take a short period. These examples are syntactically intended
for Application Insights resource context; they have not been run against a live Azure resource.

## 1. Recent requests

Answers what ran and how it ended. Expect operation, result, duration, and correlation ID.
```kusto
requests | where timestamp > ago(30m)
| project timestamp, operation=name, success, resultCode, duration, operation_Id
| order by timestamp desc
```

## 2. Overall error rate

Answers the aggregate failure percentage. Expect one row; `max_of` prevents division by zero.
```kusto
requests | where timestamp > ago(1h)
| summarize Total=count(), Failed=countif(success == false)
| extend ErrorPercentage=100.0 * Failed / max_of(Total, 1)
```

## 3. Failure rate over time

Answers which operation is degrading. Expect five-minute endpoint trends.
```kusto
requests | where timestamp > ago(1h)
| summarize Total=count(), Failed=countif(success == false) by bin(timestamp, 5m), name
| extend FailureRate=100.0 * Failed / max_of(Total, 1)
```

## 4. Endpoint latency percentiles

Answers which endpoint is slow. Expect highest P95 first.
```kusto
requests | where timestamp > ago(1h)
| summarize P50=percentile(duration,50), P95=percentile(duration,95), P99=percentile(duration,99) by name
| order by P95 desc
```

## 5. Recent exceptions

Answers what exceptions occurred. Expect type, sanitized message, and operation correlation.
```kusto
exceptions | where timestamp > ago(30m)
| project timestamp, type, outerMessage, operation_Id | order by timestamp desc
```

## 6. Failure types

Answers which deterministic failure dominates. Expect counts from custom dimensions.
```kusto
traces | where timestamp > ago(1h)
| extend FailureType=tostring(customDimensions["failure_type"])
| where isnotempty(FailureType) | summarize Count=count() by FailureType | order by Count desc
```

## 7. Failed requests with exceptions

Answers which exception belongs to a failed request. Expect correlated rows by operation ID.
```kusto
requests | where timestamp > ago(1h) and success == false
| join kind=leftouter (exceptions | where timestamp > ago(1h)
  | project operation_Id, ExceptionType=type, ExceptionMessage=outerMessage) on operation_Id
| project timestamp, name, resultCode, operation_Id, ExceptionType, ExceptionMessage
```

## 8. Traces for one request ID

Answers the event sequence for a known ID. Replace the value. Expect chronological events.
```kusto
let requestId = "replace-with-request-id";
traces | where timestamp > ago(1h)
| where tostring(customDimensions["request_id"]) == requestId
| project timestamp, severityLevel, message, customDimensions | order by timestamp asc
```

## 9. Demo dashboard summary

Answers volume, failures, error rate, P95, and dominant trace failure. Expect one compact row.
```kusto
let R=requests | where timestamp > ago(30m);
let F=traces | where timestamp > ago(30m)
| extend f=tostring(customDimensions["failure_type"]) | where isnotempty(f)
| summarize c=count() by f | top 1 by c | project DominantFailure=f;
R | summarize RequestVolume=count(), FailureCount=countif(success == false), P95Latency=percentile(duration,95)
| extend ErrorRate=100.0*FailureCount/max_of(RequestVolume,1), join_key=1
| join kind=leftouter (F | extend join_key=1) on join_key | project-away join_key*
```

## 10. Slow requests

Answers which calls exceeded a configurable threshold. Expect slowest requests first.
```kusto
let threshold = 1000ms;
requests | where timestamp > ago(1h) and duration > threshold
| project timestamp, name, duration, resultCode, operation_Id | order by duration desc
```

For workspace queries, map `requests` → `AppRequests` (`TimeGenerated`, `Name`,
`Success`, `ResultCode`, `DurationMs`, `OperationId`), `exceptions` → `AppExceptions`,
and `traces` → `AppTraces` (`Properties`). Verify the schema in the Logs explorer because
column availability can vary with ingestion mode.
