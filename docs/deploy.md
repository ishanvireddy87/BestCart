# Deploying BestCart (optional, off by default)

The hosted image is **synthetic-only**: Swiggy allows personal local use of its MCP, but anything
hosted needs their approval, so a deployed BestCart never talks to real platforms.

Nothing here runs until you turn it on, and nothing needs a card until you create AWS resources.

## What the workflow does

`.github/workflows/deploy.yml` runs after the CI workflow succeeds on `main`. If the repository
variable `DEPLOY_ENABLED` is `true`, it logs in to AWS through GitHub OIDC (no stored keys), builds
the image, and pushes it to ECR as `:latest` and as the commit SHA. An App Runner service with
auto-deploy enabled on that ECR tag then rolls out the new image.

## One-time AWS setup (you do this in your own account)

1. Create an ECR repository for the image.
2. In IAM, add GitHub as an OpenID Connect provider (`token.actions.githubusercontent.com`,
   audience `sts.amazonaws.com`).
3. Create an IAM role with this trust policy (replace the account id) and a permission policy that
   allows only the ECR push actions on that one repository (`ecr:GetAuthorizationToken`,
   `ecr:BatchCheckLayerAvailability`, `ecr:InitiateLayerUpload`, `ecr:UploadLayerPart`,
   `ecr:CompleteLayerUpload`, `ecr:PutImage`):

        {
          "Version": "2012-10-17",
          "Statement": [{
            "Effect": "Allow",
            "Principal": {"Federated": "arn:aws:iam::<ACCOUNT_ID>:oidc-provider/token.actions.githubusercontent.com"},
            "Action": "sts:AssumeRoleWithWebIdentity",
            "Condition": {
              "StringEquals": {
                "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
                "token.actions.githubusercontent.com:sub": "repo:ishanvireddy87/BestCart:ref:refs/heads/main"
              }
            }
          }]
        }

   If the first run fails with "not authorized to assume role", check the `sub` claim in the
   error against this value.
4. Create an App Runner service from that ECR image: port 8000, health check path `/health`,
   auto-deploy on, and the environment variables `BESTCART_PROVIDER` and `GOOGLE_API_KEY`
   (store the key as an App Runner secret, never in this repository).
5. In GitHub, under Settings > Secrets and variables > Actions > Variables, add `AWS_ROLE_ARN`,
   `AWS_REGION` and `ECR_REPOSITORY`, then `DEPLOY_ENABLED` = `true` last.

To switch deployment off again, set `DEPLOY_ENABLED` to anything else.

## Limits to know about

- App Runner and ECR are not free beyond trial credits; delete the service when you are done.
- The history database is SQLite inside the container, so it resets on every redeploy.
- The matching model downloads on first start, so the first boot is slow.
