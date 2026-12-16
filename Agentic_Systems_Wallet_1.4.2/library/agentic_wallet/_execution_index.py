"""Optional immutable execution locators; original records remain authoritative."""
import logging
from uuid import NAMESPACE_URL, uuid5

KIND = 'wallet.execution-index'
log = logging.getLogger('agentic_wallet')


def locator_uri(store, execution_id):
    key = uuid5(NAMESPACE_URL, 'agentic-wallet.execution.v1:' + execution_id)
    return store.user_uri + f'records/{KIND}/by-id/{key}.json'


def index_result(store, uri, kind, payload):
    if kind != 'agentic.result' or not isinstance(payload, dict):
        return
    evidence = payload.get('evidence')
    if not isinstance(evidence, dict):
        return
    queue = [evidence]
    seen = set()
    while queue:
        node = queue.pop()
        execution_id = node.get('execution_id')
        if isinstance(execution_id, str) and execution_id and execution_id not in seen:
            seen.add(execution_id)
            key = uuid5(NAMESPACE_URL, 'agentic-wallet.execution.v1:' + execution_id)
            try:
                store.record(KIND, {'execution_id': execution_id, 'record_uri': uri}, record_id=key)
            except Exception:
                # An index failure must not turn an already committed business
                # result into an invitation to rerun it. Legacy scan is retained.
                log.warning('Execution locator unavailable for %s; original evidence is retained.', execution_id)
        queue.extend(child for child in node.get('children', []) if isinstance(child, dict))
