# The rules working check's one case table (2026-12-20): the caller rerun's six cases, sourced
# by the other scripts. case_of <case> sets repo, fix, parent and subject.
# shellcheck shell=bash
BASE="$HOME/Projects/trials-rules"
case_of() {
  case "$1" in
    E1) repo=hono; fix=66daa2edef8965544c04fcad82c596ab2acdb5ee; parent=fa2c74fe5c3ce996d025d9d97bf5670c207bb82e
        subject="fix(jsx): validate attribute names to prevent XSS via key injection" ;;
    E2) repo=redis-py; fix=7339c87e4de82d7000306eeb76a4d4d8ae8a4c1d; parent=68483c138ce8e2ceba2bd123ee3d7490c8af4acf
        subject="Add handling of empty spaces during CLIENT LIST response parsing (#3797)" ;;
    E3) repo=redis-py; fix=8210f32f0175f615ee4d6b4422e15faa4235c8a4; parent=2febde0673eeab3157e24791c4048c3852f50fec
        subject="fix(search): parse RESP3 FT.SEARCH responses with bytes-typed keys (#4109)" ;;
    E4) repo=redis-py; fix=b4e0129f58b4df7e6c0ab8756e4fce8493fdce2e; parent=30b1db510df7f5bf5e08be25190b3279dc92c524
        subject="fix(pubsub): avoid UnicodeDecodeError on reconnect with binary channel names (#3944)" ;;
    K1) repo=redis-py; fix=a4b71929e1d252cd0a6c736968357a6ce2392b38; parent=0fe06b2e0142de5dcd119a1e74fa4e652d2e9e0b
        subject="Try the next sentinel when SENTINEL MASTERS returns an error reply (#4539)" ;;
    K2) repo=redis-py; fix=510586d3ab27a0877b9834da66f33203cf214e6b; parent=324577328ea8284fa6d56d13dfdc858985cda0a8
        subject="Disconnect a pipeline connection when a response callback raises (#4501)" ;;
    *) echo "unknown case $1" >&2; return 2 ;;
  esac
}
check_form() {
  case "$1" in SK|S) ;; *) echo "form must be SK (section and skill) or S (section alone)" >&2; return 2 ;; esac
}
