# Technical Guides

## Architecture

### Overview

Climweb is a Django-based web application with Wagtail CMS integration, designed for use by National Meteorological and
Hydrological Services (NMHSs) in their content management and deliver of climate information and services.

The system is designed to be modular and extensible, allowing for easy addition of new features and content types. It is
built with a focus on customization and flexibility, enabling NMHSs to tailor the system to their specific needs.

### Web Framework & CMS

- Built on Django framework with Wagtail CMS integration
- Uses ASGI (Asynchronous Server Gateway Interface) for modern web capabilities
- The system Implements both WSGI and ASGI configurations for flexibility

### Backend Architecture

The backend architecture section describes the core components of Climweb's backend.

### Pages/Apps structure

The pages/apps structure section provides an overview of how the pages/apps are organized within Climweb, using the
conventional Django app structure.

### Extending Climweb

The extending Climweb section discusses how to extend the functionality of Climweb by creating custom plugins, which add
more features and capabilities to the system.

### Management Commands

Climweb provides a set of management commands that can be used to perform various tasks related to the system's
operation and maintenance.

The management commands section provides an overview of these commands and their usage.

### Deployment

The deployment section documents ACMAD's actual CI/CD pipeline and production deployment process - the concrete
build/deploy commands, as opposed to a generic Docker installation guide.

### Subdomain Deployment

The subdomain deployment section documents an ACMAD-fork-specific customization for serving a section of the site
(e.g. Summer School) on its own subdomain, sharing the same application and database as the main site.

### TLS Certificates

The TLS certificates section documents how the host-managed Let's Encrypt certificate is issued, expanded and
renewed - the single SAN cert covering every hostname, the certbot webroot setup, the renewal timer and hooks,
and a command cheat sheet.

### ACMAD Product Migrations

The ACMAD product migrations section documents the completed file-based product importers, dashboard operations,
automatic scheduling, historical imports, source configuration, initial production seeding, and troubleshooting.

### Product Importer Feature

The Product Importer feature guide documents the shared dashboard, manual and automatic workflows, progress, stopping,
retry, source/schema configuration, and the complete lifecycle for dashboard-created importers.

### Product Subscriptions and Notifications

The product subscriptions guide documents the public subscription flow, subscriber dashboard, per-product notification
controls, automatic and manual safety rules, SMTP/Mailgun deployment, testing, privacy, and troubleshooting.

### ACMAD Project Handover

The handover section records the ACMAD implementation baseline, delivered capabilities, release and branch state,
operational commands, documentation gaps, access-transfer controls, and formal acceptance checks. It is the canonical
starting point for transferring the project to a new technical, operational, or editorial team.

### ACMAD Operations and Governance

The ACMAD-specific architecture, monitoring, access/secret ownership, disaster recovery, release management, and
content-migration guides define how the customized multi-site deployment is operated and accepted safely.

```{toctree}
---
maxdepth: 1
---
development/index
general-architecture
backup-restore
management-commands
../products/product-importer-feature
../products/acmad-product-migrations
../products/product-subscriptions-and-notifications
extending-climweb/index
deployment
subdomain-deployment
production-load-and-alerts
tls-certificates
acmad-architecture
operations-monitoring
access-and-secrets-management
disaster-recovery
release-management
content-migration-acceptance
handover/index
```
