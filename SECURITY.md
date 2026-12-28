# Security

## Report a vulnerability

Please do not put the details of a security problem in a public issue. Report it privately
through GitHub: on the repository's
[Security tab](https://github.com/redazzo/toki/security), choose "Report a vulnerability".
If that button is not there, open an issue that asks for a private contact and gives no
details.

Say what the problem is, how to reproduce it and which version (`toki --version`) you
used. toki is maintained by one person, so an answer may take some days.

## Supported versions

Only the latest release gets fixes.

## What counts

toki reads source code and keeps indexes and saved runs, which quote that code, in its
home on your machine. Under the shipped configs it sends no code anywhere; a config that
names a hosted embedding service sends code to that service, and every run says so
([where your code goes](https://redazzo.github.io/toki/privacy/)).

Unless you name another, that config is the checked repository's own `.toki/config.toml`.
A branch or a cloned repository's config can name any host, and any environment variable
as the key, so read an untrusted repository's `.toki/config.toml` before you run toki
there. This is how toki is meant to work, and not a vulnerability.

A vulnerability is a way to make toki send code to a service that no config names, or
write code anywhere but its home, a file you name on the command line and the checked
repository's own git objects, where `toki check` keeps a snapshot of your uncommitted work
until git prunes it. So is a way for the contents of a checked repository to make toki run
code.
