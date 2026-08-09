// Find user input flowing to $wpdb query methods without $wpdb->prepare()
// Catches multi-hop chains Semgrep can't reach

val wpdbSinks = cpg.call.name("query|get_var|get_row|get_results|get_col")
  .where(_.receiver.code(".*wpdb.*"))
  .whereNot(_.argument.isCall.name("prepare"))

val userSources = cpg.call.name(".*")
  .where(_.code(".*\\$_(GET|POST|REQUEST|COOKIE).*"))

val sqliFlows = wpdbSinks.reachableByFlows(userSources)
sqliFlows.map(f => (f.source.file.name.head, f.source.lineNumber.head, f.sink.code.head))
