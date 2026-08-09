// Second-order injection: user input stored via update_option/update_user_meta/update_post_meta,
// then retrieved and used in a sink (echo, $wpdb->query, include, etc.) without re-sanitization.

val storeSinks = cpg.call.name("update_option|update_user_meta|update_post_meta")
  .where(_.argument.order(2).code(".*\\$_(GET|POST|REQUEST).*"))

val retrieveSources = cpg.call.name("get_option|get_user_meta|get_post_meta")

val outputSinks = cpg.call.name("echo|print|query|get_var|get_results|include|require|eval|system|exec")

val secondOrderFlows = outputSinks.reachableByFlows(retrieveSources)
  .whereNot(_.sink.code(".*esc_html.*|.*esc_attr.*|.*prepare.*|.*sanitize.*"))

secondOrderFlows.map(f => (f.source.file.name.head, f.source.lineNumber.head, f.sink.code.head))
