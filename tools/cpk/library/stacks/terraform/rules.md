## Module structure
- Each module has `main.tf`, `variables.tf`, `outputs.tf`, `versions.tf`, `README.md`; reusable modules in `modules/<name>/`.
- Environments in `envs/<dev|staging|prod>/` call the modules; never copy resources between environments.
- `versions.tf` declares `required_version` and `required_providers` with version constraints; external modules are pinned.

## Naming and variables
- Resource names `snake_case`, without repeating the resource type (`aws_s3_bucket.logs`, not `aws_s3_bucket.logs_bucket`).
- Every variable has `type` and `description`; secrets have `sensitive = true`; outputs have `description`.
- `for_each` with stable keys instead of `count` when items differ.

## State and safety
- State in a remote backend with locking; `*.tfstate` files never in git (protected path).
- No keys in `.tf` or `.tfvars` in git; read them from a secret manager or environment variables.
- Run `plan` only; `apply` to a real environment is the approver's decision.

## Checks (GT-BUILD, GT-CLEAN)
- `terraform fmt`, `terraform validate`, tflint clean.

## Sources
- https://developer.hashicorp.com/terraform/language/style
- https://developer.hashicorp.com/terraform/language/modules/develop/structure
- https://github.com/terraform-linters/tflint
