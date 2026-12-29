#!/bin/sh
# Usage: deploy/deploy.sh [domain certificate-arn]   (needs AWS credentials)
set -e
cd "$(dirname "$0")/.."
export AWS_REGION=us-east-1 AWS_PAGER=""
STACK=uncharted-site
WWW=src/main/www/com/bpodgursky/uncharted/www
[ -n "$2" ] && PARAMS="--parameter-overrides Domain=$1 CertArn=$2"
aws cloudformation deploy --stack-name $STACK --template-file deploy/site.yaml --no-fail-on-empty-changeset $PARAMS
out() { aws cloudformation describe-stacks --stack-name $STACK --output text --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue"; }
BUCKET=$(out Bucket)
aws s3 sync $WWW "s3://$BUCKET" --only-show-errors --delete --cache-control max-age=86400 --exclude "*.glsl" --exclude "*test.html" --exclude index.html
aws s3 sync $WWW "s3://$BUCKET" --only-show-errors --exclude "*" --include "*.glsl" --cache-control max-age=86400 --content-type text/plain
aws s3 cp $WWW/index.html "s3://$BUCKET/index.html" --only-show-errors --cache-control no-cache
aws cloudfront create-invalidation --distribution-id "$(out DistributionId)" --paths "/*" --query Invalidation.Status --output text
echo "https://$(out Address)"
