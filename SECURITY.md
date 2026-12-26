# Security

## Report a vulnerability

Please do not open a public issue for a security problem. Report it privately through
GitHub: on the repository's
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
([where your code goes](https://redazzo.github.io/toki/privacy/)). A way to make toki send
code, or write it, somewhere the person running it did not name is a vulnerability. So is
a way for the contents of a checked repository to make toki run code.
