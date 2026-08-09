// Find user input flowing to privilege-escalation sinks:
// update_option, update_user_meta, wp_insert_user, wp_update_user,
// wp_set_auth_cookie, wp_set_current_user, wp_set_password, set_role

val privEscSinks = cpg.call.name(
  "update_option|update_user_meta|wp_insert_user|wp_update_user|" +
  "wp_set_auth_cookie|wp_set_current_user|wp_set_password|set_role"
)

val userSources = cpg.call.name(".*")
  .where(_.code(".*\\$_(GET|POST|REQUEST).*"))

val privEscFlows = privEscSinks.reachableByFlows(userSources)
privEscFlows.map(f => (f.source.file.name.head, f.source.lineNumber.head, f.sink.name.head, f.sink.code.head))
