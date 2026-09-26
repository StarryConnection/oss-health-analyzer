import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.OutputStream;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.YearMonth;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.regex.Pattern;

public final class HiveQueryGateway {
    private static final int PORT = 18765;
    private static final String HIVE_JDBC_URL =
            "jdbc:hive2://hiveserver2:10000/project_health_v2";
    private static final String[] ROW_FIELDS = {
            "repo", "source_run_id", "period", "period_start", "period_end",
            "commit_count", "issue_opened_count", "issue_closed_count", "pr_opened_count",
            "pr_closed_count", "pr_merged_count", "pr_merge_rate", "active_contributor_count",
            "release_count", "issue_closed_duration_sample_count", "issue_closed_median_days",
            "pr_merged_duration_sample_count", "pr_merged_median_days"
    };
    private static final Set<String> DECIMAL_FIELDS = new HashSet<>(Arrays.asList(
            "pr_merge_rate", "issue_closed_median_days", "pr_merged_median_days"));
    private static final Set<String> QUERY_PARAMETERS = new HashSet<>(Arrays.asList(
            "attempt_id", "experiment_id", "repo", "start_period", "end_period"));
    private static final Pattern ATTEMPT_ID = Pattern.compile("^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$");
    private static final Pattern EXPERIMENT_ID = Pattern.compile("^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$");
    private static final Pattern REPOSITORY = Pattern.compile(
            "^[A-Za-z0-9][A-Za-z0-9_.-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$");
    private static final Pattern PERIOD = Pattern.compile("^[1-9][0-9]{3}-(0[1-9]|1[0-2])$");
    private static final String MONTHLY_METRICS_SQL =
            "SELECT repo, source_run_id, period, period_start, period_end, "
                    + "commit_count, issue_opened_count, issue_closed_count, pr_opened_count, "
                    + "pr_closed_count, pr_merged_count, pr_merge_rate, active_contributor_count, "
                    + "release_count, issue_closed_duration_sample_count, issue_closed_median_days, "
                    + "pr_merged_duration_sample_count, pr_merged_median_days "
                    + "FROM project_health_v2.monthly_metrics "
                    + "WHERE attempt_id = ? AND experiment_id = ? AND repo = ? "
                    + "AND period >= ? AND period <= ? ORDER BY period";

    private HiveQueryGateway() {
    }

    public static void main(String[] args) throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress("0.0.0.0", PORT), 0);
        server.createContext("/health", HiveQueryGateway::health);
        server.createContext("/monthly-metrics", HiveQueryGateway::monthlyMetrics);
        server.setExecutor(Executors.newFixedThreadPool(4));
        server.start();
    }

    private static void health(HttpExchange exchange) throws IOException {
        if (!"/health".equals(exchange.getRequestURI().getPath())) {
            sendJson(exchange, 404, "{\"error\":\"not_found\"}");
        } else if (!"GET".equals(exchange.getRequestMethod())) {
            methodNotAllowed(exchange);
        } else {
            sendJson(exchange, 200, "{\"status\":\"ok\"}");
        }
    }

    private static void monthlyMetrics(HttpExchange exchange) throws IOException {
        if (!"/monthly-metrics".equals(exchange.getRequestURI().getPath())) {
            sendJson(exchange, 404, "{\"error\":\"not_found\"}");
            return;
        }
        if (!"GET".equals(exchange.getRequestMethod())) {
            methodNotAllowed(exchange);
            return;
        }
        try {
            QueryFilter filter = parseFilter(exchange.getRequestURI().getRawQuery());
            sendJson(exchange, 200, queryMonthlyMetrics(filter));
        } catch (IllegalArgumentException ex) {
            sendJson(exchange, 400, "{\"error\":\"bad_request\"}");
        } catch (Exception ex) {
            sendJson(exchange, 503, "{\"error\":\"query_unavailable\"}");
        }
    }

    private static QueryFilter parseFilter(String rawQuery) {
        if (rawQuery == null || rawQuery.isEmpty()) {
            throw new IllegalArgumentException("query parameters are required");
        }
        Map<String, String> values = new HashMap<>();
        for (String pair : rawQuery.split("&", -1)) {
            int separator = pair.indexOf('=');
            if (separator <= 0) {
                throw new IllegalArgumentException("invalid query parameter");
            }
            String name = URLDecoder.decode(pair.substring(0, separator), StandardCharsets.UTF_8);
            String value = URLDecoder.decode(pair.substring(separator + 1), StandardCharsets.UTF_8);
            if (!QUERY_PARAMETERS.contains(name) || values.putIfAbsent(name, value) != null) {
                throw new IllegalArgumentException("unexpected or repeated query parameter");
            }
        }
        if (!values.keySet().equals(QUERY_PARAMETERS)) {
            throw new IllegalArgumentException("all query parameters are required");
        }

        String attemptId = values.get("attempt_id");
        String experimentId = values.get("experiment_id");
        String repo = values.get("repo");
        String startPeriod = values.get("start_period");
        String endPeriod = values.get("end_period");
        if (!ATTEMPT_ID.matcher(attemptId).matches()
                || !EXPERIMENT_ID.matcher(experimentId).matches()
                || !REPOSITORY.matcher(repo).matches()
                || !PERIOD.matcher(startPeriod).matches()
                || !PERIOD.matcher(endPeriod).matches()) {
            throw new IllegalArgumentException("query parameters are not normalized");
        }
        YearMonth start = YearMonth.parse(startPeriod);
        YearMonth end = YearMonth.parse(endPeriod);
        if (start.isAfter(end)) {
            throw new IllegalArgumentException("period range is reversed");
        }
        return new QueryFilter(attemptId, experimentId, repo, startPeriod, endPeriod);
    }

    private static String queryMonthlyMetrics(QueryFilter filter) throws Exception {
        Class.forName("org.apache.hive.jdbc.HiveDriver");
        StringBuilder json = new StringBuilder("{\"items\":[");
        boolean firstRow = true;
        try (Connection connection = DriverManager.getConnection(HIVE_JDBC_URL, "hive", "");
             PreparedStatement statement = connection.prepareStatement(MONTHLY_METRICS_SQL)) {
            statement.setQueryTimeout(6);
            statement.setString(1, filter.attemptId);
            statement.setString(2, filter.experimentId);
            statement.setString(3, filter.repo);
            statement.setString(4, filter.startPeriod);
            statement.setString(5, filter.endPeriod);
            try (ResultSet rows = statement.executeQuery()) {
                while (rows.next()) {
                    if (!firstRow) {
                        json.append(',');
                    }
                    firstRow = false;
                    json.append('{');
                    for (int index = 0; index < ROW_FIELDS.length; index++) {
                        if (index > 0) {
                            json.append(',');
                        }
                        appendJsonString(json, ROW_FIELDS[index]);
                        json.append(':');
                        String value = rows.getString(index + 1);
                        if (index < 5) {
                            appendJsonStringOrNull(json, value);
                        } else {
                            appendMetricNumberOrNull(json, ROW_FIELDS[index], value);
                        }
                    }
                    json.append('}');
                }
            }
        }
        return json.append("]}").toString();
    }

    private static void appendMetricNumberOrNull(StringBuilder json, String field, String value)
            throws SQLException {
        if (value == null) {
            json.append("null");
            return;
        }
        try {
            if (DECIMAL_FIELDS.contains(field)) {
                json.append(new BigDecimal(value).toPlainString());
            } else {
                json.append(new BigInteger(value));
            }
        } catch (NumberFormatException ex) {
            throw new SQLException("Hive returned an invalid metric value", ex);
        }
    }

    private static void appendJsonStringOrNull(StringBuilder json, String value) {
        if (value == null) {
            json.append("null");
        } else {
            appendJsonString(json, value);
        }
    }

    private static void appendJsonString(StringBuilder json, String value) {
        json.append('"');
        for (int index = 0; index < value.length(); index++) {
            char character = value.charAt(index);
            switch (character) {
                case '"':
                    json.append("\\\"");
                    break;
                case '\\':
                    json.append("\\\\");
                    break;
                case '\b':
                    json.append("\\b");
                    break;
                case '\f':
                    json.append("\\f");
                    break;
                case '\n':
                    json.append("\\n");
                    break;
                case '\r':
                    json.append("\\r");
                    break;
                case '\t':
                    json.append("\\t");
                    break;
                default:
                    if (character < 0x20) {
                        json.append(String.format("\\u%04x", (int) character));
                    } else {
                        json.append(character);
                    }
            }
        }
        json.append('"');
    }

    private static void methodNotAllowed(HttpExchange exchange) throws IOException {
        exchange.getResponseHeaders().set("Allow", "GET");
        sendJson(exchange, 405, "{\"error\":\"method_not_allowed\"}");
    }

    private static void sendJson(HttpExchange exchange, int status, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
        exchange.getResponseHeaders().set("Cache-Control", "no-store");
        exchange.sendResponseHeaders(status, bytes.length);
        try {
            try (OutputStream output = exchange.getResponseBody()) {
                output.write(bytes);
            }
        } finally {
            exchange.close();
        }
    }

    private static final class QueryFilter {
        private final String attemptId;
        private final String experimentId;
        private final String repo;
        private final String startPeriod;
        private final String endPeriod;

        private QueryFilter(String attemptId, String experimentId, String repo,
                            String startPeriod, String endPeriod) {
            this.attemptId = attemptId;
            this.experimentId = experimentId;
            this.repo = repo;
            this.startPeriod = startPeriod;
            this.endPeriod = endPeriod;
        }
    }
}
