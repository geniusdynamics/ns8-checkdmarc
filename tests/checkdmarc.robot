*** Settings ***
Library    SSHLibrary
Library    Collections

*** Variables ***
# Names under the reserved .test TLD: nothing resolves them
${TEST_HOST}       dmarc-check.ns8-ci.test
# A domain the node can resolve in CI (the checks run against the real DNS)
${PUBLIC_DOMAIN}   example.com

*** Keywords ***
Run action
    [Arguments]    ${action}    ${data}={}
    ${output}  ${rc} =    Execute Command    api-cli run module/${module_id}/${action} --data '${data}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${action} failed: ${output}
    ${result} =    Evaluate    json.loads($output)    modules=json
    RETURN    ${result}

Action fails
    [Arguments]    ${action}    ${data}
    ${output}  ${rc} =    Execute Command    api-cli run module/${module_id}/${action} --data '${data}'
    ...    return_rc=True
    Should Not Be Equal As Integers    ${rc}  0    ${action} unexpectedly succeeded: ${output}
    RETURN    ${output}

HTTP code
    [Arguments]    ${path}    ${extra}=${EMPTY}
    ${output} =    Execute Command    curl -sk -o /dev/null -w '\%{http_code}' --max-time 90 --resolve ${TEST_HOST}:443:127.0.0.1 ${extra} https://${TEST_HOST}${path}
    RETURN    ${output}

HTTP JSON
    [Arguments]    ${path}    ${extra}=${EMPTY}
    ${output} =    Execute Command    curl -sk --max-time 90 --resolve ${TEST_HOST}:443:127.0.0.1 ${extra} https://${TEST_HOST}${path}
    ${result} =    Evaluate    json.loads($output)    modules=json
    RETURN    ${result}

Domain is checked
    [Arguments]    ${domain}
    ${result} =    Run action    list-domain-results
    ${statuses} =    Evaluate    {d['domain']: d['status'] for d in $result['domains']}
    Should Not Be Equal    ${statuses}[${domain}]    pending
    RETURN    ${statuses}[${domain}]

Redis hash field
    [Arguments]    ${key}    ${field}
    ${output} =    Execute Command    runagent redis-exec HGET ${key} ${field}
    IF    $output == 'None'    RETURN    ${EMPTY}
    RETURN    ${output}

*** Test Cases ***
Check if checkdmarc is installed correctly
    ${output}  ${rc} =    Execute Command    add-module ${IMAGE_URL} 1
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    &{output} =    Evaluate    ${output}
    Set Suite Variable    ${module_id}    ${output.module_id}

Check if invalid settings are refused
    ${output} =    Action fails    configure-module    {"host":"","web_enabled":true}
    Should Contain    ${output}    host_required
    ${output} =    Action fails    configure-module    {"host":"${TEST_HOST}","api_allowlist":["not-a-network"]}
    Should Contain    ${output}    invalid_network
    ${output} =    Action fails    configure-module    {"host":"${TEST_HOST}","domains":["no_dot"]}
    Should Contain    ${output}    invalid_domain

Check if checkdmarc can be configured
    ${data} =    Catenate    SEPARATOR=
    ...    {"host":"${TEST_HOST}","http2https":true,"lets_encrypt":false,
    ...    "web_enabled":true,"api_enabled":true,"public_checks":true,
    ...    "domains":["${PUBLIC_DOMAIN}"],"check_interval_hours":6,"metrics_enabled":true}
    Run action    configure-module    ${data}
    ${config} =    Run action    get-configuration
    Should Be Equal    ${config}[host]    ${TEST_HOST}
    Should Be True    ${config}[api_key_set]
    Should Be Equal    ${config}[endpoints][api]    https://${TEST_HOST}/api/v1
    ${text} =    Evaluate    json.dumps($config)    modules=json
    ${key} =    Run action    reveal-api-key
    Should Not Contain    ${text}    ${key}[api_key]
    Set Suite Variable    ${API_KEY}    ${key}[api_key]

Check if the secrets are private files
    ${output} =    Execute Command    stat -c '\%a' /home/${module_id}/.config/state/secrets/api_key /home/${module_id}/.config/state/secrets/app-secrets.env
    Should Be Equal    ${output}    600\n600

Check if the containers are running
    Wait Until Keyword Succeeds    3 min    10 sec    Containers are active

Check if the API answers through Traefik
    ${health} =    Wait Until Keyword Succeeds    2 min    10 sec    HTTP JSON    /api/v1/health
    Should Be Equal    ${health}[status]    ok
    Should Not Be Empty    ${health}[checkdmarc_version]
    ${code} =    HTTP code    /api/v1/domains
    Should Be Equal    ${code}    401
    ${code} =    HTTP code    /api/v1/domains    -H 'Authorization: Bearer ${API_KEY}'
    Should Be Equal    ${code}    200

Check if a public check returns a summary
    ${result} =    HTTP JSON    /api/v1/check/${PUBLIC_DOMAIN}?format=summary
    Should Be Equal    ${result}[summary][domain]    ${PUBLIC_DOMAIN}
    Should Contain    ${result}[summary]    score

Check if the web frontend renders a domain
    ${code} =    Wait Until Keyword Succeeds    2 min    10 sec    HTTP code    /
    Should Be Equal    ${code}    200
    ${code} =    HTTP code    /domain/${PUBLIC_DOMAIN}
    Should Be Equal    ${code}    200

Check if the monitored domain is checked by the scheduler
    ${status} =    Wait Until Keyword Succeeds    3 min    10 sec    Domain is checked    ${PUBLIC_DOMAIN}
    Should Contain    ${{ ['ok', 'warning', 'error'] }}    ${status}
    ${result} =    Run action    get-domain-result    {"domain":"${PUBLIC_DOMAIN}"}
    Should Be Equal    ${result}[domain]    ${PUBLIC_DOMAIN}
    Should Contain    ${result}[result]    spf
    ${result} =    Run action    check-domain    {"domain":"${PUBLIC_DOMAIN}"}
    Should Contain    ${result}[summary]    checks

Check if the metrics are exported
    ${output}  ${rc} =    Execute Command    runagent -m ${module_id} export-metrics
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0
    Should Contain    ${output}    checkdmarc_up 1
    Should Contain    ${output}    checkdmarc_domain_score{domain="${PUBLIC_DOMAIN}"}
    Should Not Contain    ${output}    ${API_KEY}
    ${rules} =    Redis hash field    module/${module_id}/metrics_alert_rules    checkdmarc
    Should Contain    ${rules}    CheckdmarcSpfTooManyLookups

Check if the web frontend can be disabled and the API restricted
    Run action    configure-module    {"web_enabled":false,"api_allowlist":["192.0.2.0/24"]}
    Wait Until Keyword Succeeds    1 min    5 sec    HTTP code is    /    404
    Wait Until Keyword Succeeds    1 min    5 sec    HTTP code is    /api/v1/health    403
    ${output} =    Execute Command    runagent -m ${module_id} systemctl --user is-active checkdmarc-web.service
    Should Not Be Equal    ${output}    active
    Run action    configure-module    {"web_enabled":true,"api_allowlist":[]}
    Wait Until Keyword Succeeds    2 min    10 sec    HTTP code is    /api/v1/health    200
    Wait Until Keyword Succeeds    2 min    10 sec    HTTP code is    /    200

Check if the domain sources are listed
    ${result} =    Run action    list-sync-sources
    Should Not Be Equal    ${result}[sources]    ${None}
    Run action    configure-module    {"sync_sources":["kumomta9"]}
    ${config} =    Run action    get-configuration
    Should Be Equal    ${config}[sync_sources]    ${{ ['kumomta9'] }}
    Run action    configure-module    {"sync_sources":[]}

Check if a domains event of an enabled source is applied
    Run action    configure-module    {"sync_sources":["kumomta9"]}
    Execute Command    runagent -m ${module_id} bash -c 'echo "{\\"module_id\\": \\"kumomta9\\", \\"domains\\": [{\\"domain\\": \\"synced.example.org\\"}]}" | apply-domains-event'
    ${config} =    Run action    get-configuration
    ${domains} =    Evaluate    [d['domain'] for d in $config['monitored_domains']]
    Should Contain    ${domains}    synced.example.org
    Run action    configure-module    {"sync_sources":[]}
    ${config} =    Run action    get-configuration
    ${domains} =    Evaluate    [d['domain'] for d in $config['monitored_domains']]
    Should Not Contain    ${domains}    synced.example.org

Check if checkdmarc is removed correctly
    ${rc} =    Execute Command    remove-module --no-preserve ${module_id}
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${output} =    Execute Command    runagent redis-exec EXISTS module/${module_id}/metrics_alert_rules
    Should Be Equal As Integers    ${output}    0

*** Keywords ***
Containers are active
    ${output} =    Execute Command    runagent -m ${module_id} systemctl --user is-active checkdmarc.service checkdmarc-api.service checkdmarc-web.service
    Should Be Equal    ${output}    active\nactive\nactive

HTTP code is
    [Arguments]    ${path}    ${expected}
    ${code} =    HTTP code    ${path}
    Should Be Equal    ${code}    ${expected}
