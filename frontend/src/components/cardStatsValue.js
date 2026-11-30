// The card editor's value for `card_stats`: one change never drops the other parts (the Combat area among them).
export const patchStats = (value, patch) => ({ ...(value || {}), stats: value?.stats || [], zero_rules: value?.zero_rules || [], ...patch });
