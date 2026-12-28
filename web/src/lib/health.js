// The rules behind the health score, the review queue and "complete": no browser or interface code, so they can be tested.

export const lyDone = (ly) => (ly ? ly.synced + ly.instrumental : 0);
export const lyTotal = (ly) => (ly ? ly.synced + ly.instrumental + ly.plain + ly.none : 0);
/** Songs that have their lyrics, synchronized or not, or need none. */
export const lyCovered = (ly) => (ly ? lyDone(ly) + ly.plain : 0);
export const lyricsFull = (al) => lyTotal(al.ly) > 0 && lyCovered(al.ly) === lyTotal(al.ly);
