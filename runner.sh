#!/usr/bin/env bash
# Makes a one-time key, publishes only its public half, then runs locked jobs until 25 quiet minutes pass.
set -u
W=/tmp/edit; mkdir -p $W/keep; cp reply.pub.pem $W/
openssl genrsa -out $W/k.pem 3072 2>/dev/null
git config user.name edit-runner; git config user.email edit-runner@users.noreply.github.com
put(){ # put FILES... on their own one-commit branch
  local b=$1; shift; rm -rf $W/o; mkdir $W/o; cp "$@" $W/o/
  ( cd $W/o && git init -q -b x && git add -A && git -c user.name=edit-runner -c user.email=edit-runner@users.noreply.github.com commit -qm locked \
    && git -c http.extraheader="$(git -C $GITHUB_WORKSPACE config --get http.https://github.com/.extraheader)" push -qf https://github.com/$GITHUB_REPOSITORY x:refs/heads/$b ) >/dev/null 2>&1
}
[ -n "$(git config --get http.https://github.com/.extraheader)" ] || echo "note: no push header in config"
openssl rsa -in $W/k.pem -pubout -out $W/runner.pub.pem 2>/dev/null
echo "$GITHUB_RUN_ID" > $W/run.txt
put lv-edit-key $W/runner.pub.pem $W/run.txt && echo "key up"
n=1; quiet=0
while [ $quiet -lt 150 ]; do
  sleep 10; quiet=$((quiet+1))
  git fetch -q --depth 1 origin lv-edit 2>/dev/null || continue
  git cat-file -e FETCH_HEAD:jobs/$GITHUB_RUN_ID-$n.key 2>/dev/null || continue
  git show FETCH_HEAD:jobs/$GITHUB_RUN_ID-$n.key > $W/jk; git show FETCH_HEAD:jobs/$GITHUB_RUN_ID-$n.enc > $W/je
  openssl pkeyutl -decrypt -inkey $W/k.pem -pkeyopt rsa_padding_mode:oaep -in $W/jk -out $W/jp 2>/dev/null
  mkdir -p $W/j$n/out; openssl enc -d -aes-256-cbc -pbkdf2 -pass file:$W/jp -in $W/je 2>/dev/null | tar x -C $W/j$n 2>/dev/null
  echo "job $n started"
  ( cd $W/j$n && KEEP=$W/keep timeout 5400 bash run.sh > out/log.txt 2>&1; echo "exit $?" >> out/log.txt )
  tar c -C $W/j$n/out . > $W/r.tar; openssl rand -out $W/rp 32
  rm -f $W/res.*; openssl enc -aes-256-cbc -pbkdf2 -pass file:$W/rp -in $W/r.tar -out $W/r.enc
  openssl pkeyutl -encrypt -pubin -inkey $W/reply.pub.pem -pkeyopt rsa_padding_mode:oaep -in $W/rp -out $W/res.key
  split -b 45M $W/r.enc $W/res.enc.
  put lv-edit-out-$n $W/res.key $W/res.enc.* && echo "job $n back"
  n=$((n+1)); quiet=0
done
echo done
