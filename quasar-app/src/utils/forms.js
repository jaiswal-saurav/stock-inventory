/** Helpers shared by form dialogs. */

/** Turn '' into null so the API clears optional fields instead of rejecting empty text. */
export function blankToNull (obj) {
  const out = {}
  Object.entries(obj).forEach(([k, v]) => { out[k] = v === '' || v === undefined ? null : v })
  return out
}

/** Copy only the keys of `template` from `record`, replacing null with ''. */
export function pick (template, record) {
  const out = { ...template }
  Object.keys(template).forEach(k => {
    if (record && record[k] !== undefined && record[k] !== null) out[k] = record[k]
  })
  return out
}

/** Apply an API error to a form: 400/409 field errors inline, a toast otherwise. */
export function applyApiError (vm, err, notifyError) {
  if ((err.status === 400 || err.status === 409) && err.details && Object.keys(err.details).length) {
    vm.errors = err.details
    if (err.status === 409) notifyError(err)
  } else {
    notifyError(err)
  }
}
