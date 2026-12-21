// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

/**
 * 管理端：用户与组织域（组织 / 角色 / 权限 / 计划）
 */
export const adminIdentity = {
  'admin.identity.nav.aria': 'User and organization sections',
  'admin.identity.nav.users': 'Users',
  'admin.identity.nav.roles': 'Roles',
  'admin.identity.nav.permissions': 'Permissions',
  'admin.identity.nav.organizations': 'Organizations',
  'admin.identity.nav.plans': 'Plans',

  'admin.identity.refresh': 'Refresh',
  'admin.identity.loading': 'Loading...',
  'admin.identity.cancel': 'Cancel',
  'admin.identity.save': 'Save',
  'admin.identity.saving': 'Saving...',
  'admin.identity.delete': 'Delete',
  'admin.identity.loadFailed': 'Failed to load data',

  'admin.identity.org.title': 'Organizations',
  'admin.identity.org.description':
    'Organizations are permission boundaries. Members join an organization, then receive roles inside it.',
  'admin.identity.org.noReadPermission': 'You do not have permission to view organization management.',
  'admin.identity.org.searchPlaceholder': 'Search name or slug',
  'admin.identity.org.statusAll': 'All statuses',
  'admin.identity.org.statusActive': 'Active',
  'admin.identity.org.statusArchived': 'Archived',
  'admin.identity.org.create': 'New organization',
  'admin.identity.org.createTitle': 'New organization',
  'admin.identity.org.createDescription':
    'The owner is added as a member and receives the built-in owner role.',
  'admin.identity.org.slug': 'Slug',
  'admin.identity.org.slugHint': 'Lowercase letters, digits and hyphens',
  'admin.identity.org.name': 'Name',
  'admin.identity.org.descriptionField': 'Description',
  'admin.identity.org.owner': 'Owner',
  'admin.identity.org.ownerPlaceholder': 'Search and select the owner (regular users only)',
  'admin.identity.org.ownerBadge': 'Owner',
  'admin.identity.org.transferOwner': 'Make owner',
  'admin.identity.org.transferConfirmTitle': 'Transfer ownership',
  'admin.identity.org.transferConfirmDescription':
    'Transfer ownership to "{username}"? The previous owner loses the owner role and leaves the organization.',
  'admin.identity.org.transferSuccess': 'Ownership transferred',
  'admin.identity.org.transferFailed': 'Failed to transfer ownership',
  'admin.identity.org.delete': 'Delete',
  'admin.identity.org.deleteConfirmTitle': 'Delete organization',
  'admin.identity.org.deleteConfirmDescription':
    'Delete "{name}"? Members, organization roles and grants are removed with it, its subscription is voided, and this cannot be undone.',
  'admin.identity.org.deleteSuccess': 'Organization deleted',
  'admin.identity.org.deleteFailed': 'Failed to delete the organization',
  'admin.identity.org.editTitle': 'Edit organization',
  'admin.identity.org.editDescription':
    'Update the slug, name, description and subscription plan. The slug must be unique across the platform.',
  'admin.identity.org.editSuccess': 'Organization updated',
  'admin.identity.org.editFailed': 'Failed to update the organization',
  'admin.identity.org.plan': 'Plan',
  'admin.identity.org.planNone': 'No subscription',
  'admin.identity.org.createSuccess': 'Organization created',
  'admin.identity.org.createFailed': 'Failed to create the organization',
  'admin.identity.org.empty': 'No organizations yet',
  'admin.identity.org.memberCount': '{count} members',
  'admin.identity.org.planLabel': 'Plan',
  'admin.identity.org.manageMembers': 'Members',
  'admin.identity.org.membersTitle': 'Members of {name}',
  'admin.identity.org.membersEmpty': 'This organization has no members',
  'admin.identity.org.addMember': 'Add member',
  'admin.identity.org.addMemberTitle': 'Add member',
  'admin.identity.org.searchUser': 'Search user',
  'admin.identity.userPicker.searchPlaceholder': 'Search by username, display name or phone',
  'admin.identity.userPicker.exactPlaceholder': 'Enter full username or phone number',
  'admin.identity.userPicker.search': 'Search',
  'admin.identity.userPicker.empty': 'No matching users',
  'admin.identity.userPicker.loadFailed': 'Failed to load users',
  'admin.identity.userPicker.loadMore': 'Load more',
  'admin.identity.userPicker.clear': 'Clear selected user',
  'admin.identity.org.roles': 'Roles in this organization',
  'admin.identity.org.rolesEmpty': 'No roles granted',
  'admin.identity.org.remove': 'Remove',
  'admin.identity.org.removeConfirmTitle': 'Remove member',
  'admin.identity.org.removeConfirmDescription':
    'Remove "{name}" from this organization? Their roles inside it are revoked.',
  'admin.identity.org.removeSuccess': 'Member removed',
  'admin.identity.org.removeFailed': 'Failed to remove the member',
  'admin.identity.org.addSuccess': 'Member added',
  'admin.identity.org.addFailed': 'Failed to add the member',
  'admin.identity.org.loadFailed': 'Failed to load organizations',
  'admin.identity.org.memberLoadFailed': 'Failed to load members',
  'admin.identity.org.platformRole': 'Platform identity',
  'admin.identity.org.activeOrganization': 'Active organization',
  'admin.identity.org.selectOrganization': 'Select an organization',
  'admin.identity.org.switchFailed': 'Failed to switch the organization',
  'admin.identity.org.editRoles': 'Edit roles',
  'admin.identity.org.rolesUpdated': 'Member roles updated',

  'admin.identity.roles.title': 'Roles',
  'admin.identity.roles.description':
    'A role is a set of permission codes. Permissions describe actions; roles only bundle them.',
  'admin.identity.roles.template.owner.name': 'Owner',
  'admin.identity.roles.template.owner.description': 'Full control of the organization',
  'admin.identity.roles.template.admin.name': 'Admin',
  'admin.identity.roles.template.admin.description': 'Manage members, roles and assets',
  'admin.identity.roles.template.member.name': 'Member',
  'admin.identity.roles.template.member.description': 'Use and edit organization assets',
  'admin.identity.roles.template.readingMember.name': 'Reading Member',
  'admin.identity.roles.template.readingMember.description':
    'Read-only access for members in training',
  'admin.identity.roles.platformDefault.superAdmin.name': 'Super Admin',
  'admin.identity.roles.platformDefault.superAdmin.description':
    'Platform-wide administrator',
  'admin.identity.roles.platformDefault.admin.name': 'Platform Admin',
  'admin.identity.roles.platformDefault.admin.description':
    'Manages the platform with delegated permissions',
  'admin.identity.roles.platformDefault.user.name': 'Standard User',
  'admin.identity.roles.platformDefault.user.description':
    'Uses authorized platform capabilities',
  'admin.identity.roles.scopeSystem': 'System templates',
  'admin.identity.roles.scopeOrganization': 'Organization roles',
  'admin.identity.roles.systemBadge': 'Built-in',
  'admin.identity.roles.create': 'New role',
  'admin.identity.roles.createTitle': 'New organization role',
  'admin.identity.roles.key': 'Key',
  'admin.identity.roles.name': 'Name',
  'admin.identity.roles.descriptionField': 'Description',
  'admin.identity.roles.permissions': 'Permissions',
  'admin.identity.roles.createSuccess': 'Role created',
  'admin.identity.roles.createFailed': 'Failed to create the role',
  'admin.identity.roles.empty': 'No roles in this scope',
  'admin.identity.roles.assignmentCount': '{count} assignments',
  'admin.identity.roles.permissionCount': '{count} permissions',
  'admin.identity.roles.saveSuccess': 'Role updated',
  'admin.identity.roles.saveFailed': 'Failed to update the role',
  'admin.identity.roles.readonlyHint': 'Built-in roles are read-only',
  'admin.identity.roles.platformReadonlyHint':
    'Platform roles describe what that platform identity can do. You can assign permissions here; super administrators always have every permission.',
  'admin.identity.roles.superAdminAllPermissions':
    'Super administrators always have every permission and cannot be modified.',
  'admin.identity.roles.systemNameReadonlyHint':
    'Built-in role names are read-only; permissions can be configured.',
  'admin.identity.roles.deleteSuccess': 'Role deleted',
  'admin.identity.roles.deleteFailed': 'Failed to delete the role',
  'admin.identity.roles.deleteConfirmTitle': 'Delete role',
  'admin.identity.roles.deleteConfirmDescription':
    'Delete role "{name}"? Roles still assigned to users cannot be deleted.',
  'admin.identity.roles.loadFailed': 'Failed to load roles',
  'admin.identity.roles.selectOrganization': 'Select an organization first',
  'admin.identity.roles.noReadPermission': 'You do not have permission to view roles.',
  'admin.identity.roles.catalogNoPermission':
    'You do not have permission to view the permission catalog; role permissions cannot be viewed or edited.',

  'admin.identity.permissions.title': 'Permissions',
  'admin.identity.permissions.description':
    'Permission codes are action-level capabilities. They are grouped by category and cannot be granted directly.',
  'admin.identity.permissions.noReadPermission':
    'You do not have permission to view the permission catalog.',
  'admin.identity.permissions.searchPlaceholder': 'Search permission code',
  'admin.identity.permissions.empty': 'No permissions match the query',
  'admin.identity.permissions.builtin': 'Built-in',
  'admin.identity.permissions.category.page': 'Admin page access',
  'admin.identity.permissions.category.organization': 'Organization',
  'admin.identity.permissions.category.asset': 'Frontend assets',
  'admin.identity.permissions.category.library': 'Library',
  'admin.identity.permissions.category.session': 'Sessions',
  'admin.identity.permissions.category.admin': 'Administration',
  'admin.identity.permissions.category.billing': 'Billing',

  'admin.identity.permissions.item.org.read.name': 'View organization',
  'admin.identity.permissions.item.org.read.description':
    'View organization profile and members',
  'admin.identity.permissions.item.org.write.name': 'Edit organization',
  'admin.identity.permissions.item.org.write.description':
    'Edit organization profile and status',
  'admin.identity.permissions.item.org.member.invite.name': 'Invite members',
  'admin.identity.permissions.item.org.member.invite.description':
    'Add members to the organization',
  'admin.identity.permissions.item.org.member.remove.name': 'Remove members',
  'admin.identity.permissions.item.org.member.remove.description':
    'Remove members from the organization',
  'admin.identity.permissions.item.org.role.manage.name': 'Manage roles',
  'admin.identity.permissions.item.org.role.manage.description':
    'Create and edit organization roles',
  'admin.identity.permissions.item.org.plan.manage.name': 'Manage organization plan',
  'admin.identity.permissions.item.org.plan.manage.description':
    'Assign the organization subscription plan',
  'admin.identity.permissions.item.asset.bot.read.name': 'View bots',
  'admin.identity.permissions.item.asset.bot.read.description':
    'View bots owned by the organization',
  'admin.identity.permissions.item.asset.bot.write.name': 'Edit bots',
  'admin.identity.permissions.item.asset.bot.write.description':
    'Create and edit bots',
  'admin.identity.permissions.item.asset.bot.publish.name': 'Publish bots',
  'admin.identity.permissions.item.asset.bot.publish.description':
    'Publish bots to the organization',
  'admin.identity.permissions.item.asset.mcp.read.name': 'View MCP services',
  'admin.identity.permissions.item.asset.mcp.read.description':
    'View MCP services',
  'admin.identity.permissions.item.asset.mcp.write.name': 'Edit MCP services',
  'admin.identity.permissions.item.asset.mcp.write.description':
    'Create and edit MCP services',
  'admin.identity.permissions.item.asset.a2a.read.name': 'View A2A services',
  'admin.identity.permissions.item.asset.a2a.read.description':
    'View A2A services',
  'admin.identity.permissions.item.asset.a2a.write.name': 'Edit A2A services',
  'admin.identity.permissions.item.asset.a2a.write.description':
    'Create and edit A2A services',
  'admin.identity.permissions.item.asset.skill.read.name': 'View skills',
  'admin.identity.permissions.item.asset.skill.read.description': 'View skills',
  'admin.identity.permissions.item.asset.skill.write.name': 'Edit skills',
  'admin.identity.permissions.item.asset.skill.write.description':
    'Create and edit skills',
  'admin.identity.permissions.item.asset.task.read.name': 'View tasks',
  'admin.identity.permissions.item.asset.task.read.description':
    'View the task list and session details',
  'admin.identity.permissions.item.asset.task.write.name': 'Manage tasks',
  'admin.identity.permissions.item.asset.task.write.description':
    'Create tasks and send messages, rename, fork or delete tasks',
  'admin.identity.permissions.item.asset.task.overview.read.name':
    'View task overview',
  'admin.identity.permissions.item.asset.task.overview.read.description':
    'View the read-only task ledger overview',
  'admin.identity.permissions.item.asset.automation.read.name':
    'View automation',
  'admin.identity.permissions.item.asset.automation.read.description':
    'View scheduled tasks, execution history, templates and routines',
  'admin.identity.permissions.item.asset.automation.write.name':
    'Manage automation',
  'admin.identity.permissions.item.asset.automation.write.description':
    'Create, edit, toggle, trigger or delete automation tasks',
  'admin.identity.permissions.item.asset.library.knowledge.read.name':
    'View knowledge bases',
  'admin.identity.permissions.item.asset.library.knowledge.read.description':
    'View knowledge bases, documents and chunks',
  'admin.identity.permissions.item.asset.library.knowledge.write.name':
    'Manage knowledge bases',
  'admin.identity.permissions.item.asset.library.knowledge.write.description':
    'Create, edit or delete knowledge bases, documents and chunks',
  'admin.identity.permissions.item.asset.library.drive.read.name':
    'View drive files',
  'admin.identity.permissions.item.asset.library.drive.read.description':
    'View and download files in the drive',
  'admin.identity.permissions.item.asset.library.drive.write.name':
    'Manage drive files',
  'admin.identity.permissions.item.asset.library.drive.write.description':
    'Upload, edit, delete, share or grant drive files',
  'admin.identity.permissions.item.library.read.name': 'View library',
  'admin.identity.permissions.item.library.read.description':
    'Browse and download library files',
  'admin.identity.permissions.item.library.write.name': 'Edit library',
  'admin.identity.permissions.item.library.write.description':
    'Upload, move and delete library files',
  'admin.identity.permissions.item.library.share.name': 'Share library',
  'admin.identity.permissions.item.library.share.description':
    'Create internal shares and public links',
  'admin.identity.permissions.item.session.create.name': 'Start sessions',
  'admin.identity.permissions.item.session.create.description':
    'Create new task sessions',
  'admin.identity.permissions.item.session.manage.name': 'Manage sessions',
  'admin.identity.permissions.item.session.manage.description':
    'Stop or delete task sessions',
  'admin.identity.permissions.item.admin.users.read.name': 'View users',
  'admin.identity.permissions.item.admin.users.read.description':
    'View the platform user directory',
  'admin.identity.permissions.item.admin.users.write.name': 'Edit users',
  'admin.identity.permissions.item.admin.users.write.description':
    'Create, edit and disable users',
  'admin.identity.permissions.item.admin.settings.read.name': 'View settings',
  'admin.identity.permissions.item.admin.settings.read.description':
    'View Agent general config and other platform settings (sensitive settings remain super-admin-only)',
  'admin.identity.permissions.item.admin.settings.write.name': 'Edit settings',
  'admin.identity.permissions.item.admin.settings.write.description':
    'Edit Agent general config and other platform settings (sensitive settings remain super-admin-only)',
  'admin.identity.permissions.item.admin.model.read.name': 'View model providers',
  'admin.identity.permissions.item.admin.model.read.description':
    'View model provider catalog, classification, usage and audit records',
  'admin.identity.permissions.item.admin.model.write.name': 'Manage model providers',
  'admin.identity.permissions.item.admin.model.write.description':
    'Create, edit, toggle, probe or delete model provider configurations',
  'admin.identity.permissions.item.admin.releases.read.name': 'View desktop releases',
  'admin.identity.permissions.item.admin.releases.read.description':
    'View desktop release records',
  'admin.identity.permissions.item.admin.releases.write.name': 'Manage desktop releases',
  'admin.identity.permissions.item.admin.releases.write.description':
    'Publish or delete desktop release records',
  'admin.identity.permissions.item.admin.organizations.read.name': 'View organization management',
  'admin.identity.permissions.item.admin.organizations.read.description':
    'View organizations and member details in organization management',
  'admin.identity.permissions.item.admin.skill.read.name': 'View skill management',
  'admin.identity.permissions.item.admin.skill.read.description':
    'View skills, details and versions in skill management',
  'admin.identity.permissions.item.admin.skill.write.name': 'Edit skill management',
  'admin.identity.permissions.item.admin.skill.write.description':
    'Edit, publish, enable, disable or roll back skills',
  'admin.identity.permissions.item.admin.bot.read.name': 'View Bot management',
  'admin.identity.permissions.item.admin.bot.read.description':
    'View bots, versions and ACL grants in Bot management',
  'admin.identity.permissions.item.admin.bot.write.name': 'Edit Bot management',
  'admin.identity.permissions.item.admin.bot.write.description':
    'Create bots, publish versions, toggle status and configure ACL grants',
  'admin.identity.permissions.item.admin.mcp.read.name': 'View MCP management',
  'admin.identity.permissions.item.admin.mcp.read.description':
    'View MCP services, health status and tool lists',
  'admin.identity.permissions.item.admin.mcp.write.name': 'Edit MCP management',
  'admin.identity.permissions.item.admin.mcp.write.description':
    'Create, edit, delete or toggle MCP services',
  'admin.identity.permissions.item.admin.a2a.read.name': 'View A2A management',
  'admin.identity.permissions.item.admin.a2a.read.description':
    'View A2A services and configuration details',
  'admin.identity.permissions.item.admin.a2a.write.name': 'Edit A2A management',
  'admin.identity.permissions.item.admin.a2a.write.description':
    'Create, edit, delete or toggle A2A services',
  'admin.identity.permissions.item.admin.server.overview.read.name': 'View service usage',
  'admin.identity.permissions.item.admin.server.overview.read.description':
    'View user-created MCP / A2A service calls and status',
  'admin.identity.permissions.item.admin.tools.read.name': 'View tool packs',
  'admin.identity.permissions.item.admin.tools.read.description':
    'View tool packs and tool loading status',
  'admin.identity.permissions.item.admin.content.governance.read.name': 'View content governance',
  'admin.identity.permissions.item.admin.content.governance.read.description':
    'View cross-user memories and personal skills',
  'admin.identity.permissions.item.admin.content.governance.write.name': 'Edit content governance',
  'admin.identity.permissions.item.admin.content.governance.write.description':
    'Archive user memories and personal skills',
  'admin.identity.permissions.item.admin.content.review.read.name': 'View content review',
  'admin.identity.permissions.item.admin.content.review.read.description':
    'View the content review queue',
  'admin.identity.permissions.item.admin.content.review.write.name': 'Edit content review',
  'admin.identity.permissions.item.admin.content.review.write.description':
    'Approve or reject content review submissions',
  'admin.identity.permissions.item.admin.asset.overview.read.name': 'View asset overview',
  'admin.identity.permissions.item.admin.asset.overview.read.description':
    'View platform asset overview and ownership distribution',
  'admin.identity.permissions.item.admin.asset.orphans.read.name': 'View orphan assets',
  'admin.identity.permissions.item.admin.asset.orphans.read.description':
    'View the orphan asset report',
  'admin.identity.permissions.item.admin.asset.orphans.write.name': 'Manage orphan assets',
  'admin.identity.permissions.item.admin.asset.orphans.write.description':
    'Archive orphan skills',
  'admin.identity.permissions.item.billing.plan.manage.name': 'Manage plans',
  'admin.identity.permissions.item.billing.plan.manage.description':
    'Edit plans and subscriptions',
  'admin.identity.permissions.item.admin.roles.read.name': 'View roles',
  'admin.identity.permissions.item.admin.roles.read.description':
    'View roles and their permissions',
  'admin.identity.permissions.item.admin.roles.write.name': 'Edit roles',
  'admin.identity.permissions.item.admin.roles.write.description':
    'Create, edit and delete roles within your own permissions',
  'admin.identity.permissions.item.admin.permissions.read.name': 'View permission catalog',
  'admin.identity.permissions.item.admin.permissions.read.description':
    'View the permission catalog',
  'admin.identity.permissions.item.admin.permissions.org.read.name':
    'View organization role permissions',
  'admin.identity.permissions.item.admin.permissions.org.read.description':
    'View permissions available to organization roles',
  'admin.identity.permissions.item.admin.drive.read.name': 'View drive quotas',
  'admin.identity.permissions.item.admin.drive.read.description':
    'View drive usage and quotas',
  'admin.identity.permissions.item.admin.drive.write.name': 'Edit drive quotas',
  'admin.identity.permissions.item.admin.drive.write.description':
    'Edit drive quotas and recompute usage',
  'admin.identity.permissions.item.admin.audit.read.name': 'View authorization audit',
  'admin.identity.permissions.item.admin.audit.read.description':
    'View platform authorization audit events',
  'admin.identity.permissions.item.org.audit.read.name': 'View organization audit',
  'admin.identity.permissions.item.org.audit.read.description':
    'View organization authorization audit events',
  'admin.identity.permissions.item.org.user.read.name': 'View organization users',
  'admin.identity.permissions.item.org.user.read.description':
    'View users inside the organization',
  'admin.identity.permissions.item.org.user.write.name': 'Edit organization users',
  'admin.identity.permissions.item.org.user.write.description':
    'Add, update and remove organization users',
  'admin.identity.permissions.item.page.admin.users.name': 'User management',
  'admin.identity.permissions.item.page.admin.users.description':
    'Access the user management page',
  'admin.identity.permissions.item.page.admin.roles.name': 'Role management',
  'admin.identity.permissions.item.page.admin.roles.description':
    'Access the role management page',
  'admin.identity.permissions.item.page.admin.permissions.name': 'Permission management',
  'admin.identity.permissions.item.page.admin.permissions.description':
    'Access the permission management page',
  'admin.identity.permissions.item.page.admin.organizations.name': 'Organization management',
  'admin.identity.permissions.item.page.admin.organizations.description':
    'Access the organization management page',
  'admin.identity.permissions.item.page.admin.assets.name': 'Asset overview',
  'admin.identity.permissions.item.page.admin.assets.description':
    'Access the asset overview page',
  'admin.identity.permissions.item.page.admin.services.name': 'Service management',
  'admin.identity.permissions.item.page.admin.services.description':
    'Access the service management page',
  'admin.identity.permissions.item.page.admin.skills.name': 'Skill management',
  'admin.identity.permissions.item.page.admin.skills.description':
    'Access the skill management page',
  'admin.identity.permissions.item.page.admin.bots.name': 'Bot management',
  'admin.identity.permissions.item.page.admin.bots.description':
    'Access the bot management page',
  'admin.identity.permissions.item.page.admin.model.name': 'Model providers',
  'admin.identity.permissions.item.page.admin.model.description':
    'Access the model providers page',
  'admin.identity.permissions.item.page.admin.toolpacks.name': 'Tool packs',
  'admin.identity.permissions.item.page.admin.toolpacks.description':
    'Access the tool packs page',
  'admin.identity.permissions.item.page.admin.content.name': 'Content governance',
  'admin.identity.permissions.item.page.admin.content.description':
    'Access the content governance page',
  'admin.identity.permissions.item.page.admin.reviews.name': 'Content review',
  'admin.identity.permissions.item.page.admin.reviews.description':
    'Access the content review page',
  'admin.identity.permissions.item.page.admin.releases.name': 'Desktop releases',
  'admin.identity.permissions.item.page.admin.releases.description':
    'Access the desktop releases page',
  'admin.identity.permissions.item.page.admin.orphans.name': 'Orphan assets',
  'admin.identity.permissions.item.page.admin.orphans.description':
    'Access the orphan assets page',
  'admin.identity.permissions.item.page.admin.drivequota.name': 'Drive quota',
  'admin.identity.permissions.item.page.admin.drivequota.description':
    'Access the drive quota page',
  'admin.identity.permissions.item.page.admin.config.name': 'General settings',
  'admin.identity.permissions.item.page.admin.config.description':
    'Access the general settings page',
  'admin.identity.permissions.item.page.organization.overview.name': 'Organization overview',
  'admin.identity.permissions.item.page.organization.overview.description':
    'Access the organization overview page',
  'admin.identity.permissions.item.page.organization.members.name': 'Organization members',
  'admin.identity.permissions.item.page.organization.members.description':
    'Access the organization members page',
  'admin.identity.permissions.item.page.organization.roles.name': 'Organization roles',
  'admin.identity.permissions.item.page.organization.roles.description':
    'Access the organization roles page',
  'admin.identity.permissions.item.page.organization.permissions.name': 'Organization permissions',
  'admin.identity.permissions.item.page.organization.permissions.description':
    'Access the organization permissions page',
  'admin.identity.permissions.item.page.organization.audit.name': 'Organization audit log',
  'admin.identity.permissions.item.page.organization.audit.description':
    'Access the organization audit page',

  'admin.identity.plans.title': 'Subscription plans',
  'admin.identity.plans.description':
    'Plans define quotas and capability ceilings. They never grant permissions.',
  'admin.identity.plans.defaultBadge': 'Default',
  'admin.identity.plans.entitlements': 'Entitlements',
  'admin.identity.plans.noEntitlements': 'No entitlements',
  'admin.identity.plans.addEntitlement': 'Add entitlement',
  'admin.identity.plans.customEntitlement': 'Custom entitlement',
  'admin.identity.plans.removeEntitlement': 'Remove entitlement',
  'admin.identity.plans.empty': 'No plans configured',
  'admin.identity.plans.assignTitle': 'Assign subscription',
  'admin.identity.plans.assignUser': 'Assign to user',
  'admin.identity.plans.assignOrg': 'Assign to organization',
  'admin.identity.plans.subjectId': 'Target ID',
  'admin.identity.plans.assignSuccess': 'Subscription updated',
  'admin.identity.plans.assignFailed': 'Failed to update the subscription',
  'admin.identity.plans.saveSuccess': 'Plan updated',
  'admin.identity.plans.saveFailed': 'Failed to update the plan',
  'admin.identity.plans.loadFailed': 'Failed to load plans',
  'admin.identity.plans.entitlementKey': 'Entitlement',
  'admin.identity.plans.entitlementValue': 'Value',
  'admin.identity.plans.entitlementHint':
    'Edit a value and save to update the plan; values must be numbers, booleans or strings.',
  'admin.identity.plans.noteOrgWins': 'Organization subscriptions take precedence over user subscriptions.',
  'admin.identity.plans.scope': 'Category',
  'admin.identity.plans.planName': 'Plan name',
  'admin.identity.plans.planDescription': 'Description',
  'admin.identity.plans.namePreset': 'Name preset',
  'admin.identity.plans.namePresetCustom': 'Custom',
  'admin.identity.plans.assignTarget': 'Assign target',
  'admin.identity.plans.searchUserPlaceholder': 'Search username or phone',
  'admin.identity.plans.searchNoResults': 'No matching users',
  'admin.identity.plans.selectedUser': 'Selected user',
  'admin.identity.plans.scopePersonal': 'Personal plan',
  'admin.identity.plans.scopeOrganization': 'Organization plan',
  'admin.identity.plans.scopeBoth': 'Legacy (both)',
  'admin.identity.plans.status': 'Status',
  'admin.identity.plans.statusActive': 'Active',
  'admin.identity.plans.statusDisabled': 'Disabled',
  'admin.identity.plans.scopeFilterAll': 'All',
  'admin.identity.plans.scopeFilterPersonal': 'Personal',
  'admin.identity.plans.scopeFilterOrganization': 'Organization',
  'admin.identity.plans.createTitle': 'New plan',
  'admin.identity.plans.createKey': 'Plan key',
  'admin.identity.plans.createName': 'Plan name',
  'admin.identity.plans.createDescription': 'Description',
  'admin.identity.plans.createRank': 'Rank',
  'admin.identity.plans.createScope': 'Category',
  'admin.identity.plans.createSubmit': 'Create',
  'admin.identity.plans.createSuccess': 'Plan created',
  'admin.identity.plans.createFailed': 'Failed to create the plan',
  'admin.identity.plans.edit': 'Edit',
  'admin.identity.plans.editTitle': 'Edit plan',
  'admin.identity.plans.deleteTitle': 'Delete plan',
  'admin.identity.plans.deleteConfirm': 'Delete plan "{name}"? This cannot be undone.',
  'admin.identity.plans.deleteSuccess': 'Plan deleted',
  'admin.identity.plans.deleteFailed': 'Failed to delete the plan',
  'admin.identity.plans.creditsMonthly': 'Credits per period',
  'admin.identity.plans.creditsSignupGrant': 'Signup bonus credits',
  'admin.identity.plans.creditsSignupValidDays': 'Signup bonus valid days',
  'admin.identity.plans.creditsPeriodDays': 'Fallback period days',
  'admin.identity.plans.creditsTokenRate': 'Tokens per credit',
  'admin.identity.plans.creditsGrant': 'Grant credits',
  'admin.identity.plans.creditsGrantUser': 'Grant to user',
  'admin.identity.plans.creditsGrantOrg': 'Grant to organization',
  'admin.identity.plans.creditsGrantAmount': 'Amount',
  'admin.identity.plans.creditsGrantReason': 'Reason',
  'admin.identity.plans.creditsGrantSuccess': 'Credits granted',
  'admin.identity.plans.creditsGrantFailed': 'Failed to grant credits',
  'admin.identity.plans.adjustCredits': 'Adjust credits',
  'admin.identity.plans.adjustAmount': 'Amount (positive grants, negative revokes)',
  'admin.identity.plans.adjustReason': 'Reason',
  'admin.identity.plans.adjustSuccess': 'Credits adjusted',
  'admin.identity.plans.creditsPricing': 'Credit pricing',
  'admin.identity.plans.defaultTokenRate': 'Default tokens per credit',
  'admin.identity.plans.modelMultipliers': 'Model multipliers',
  'admin.identity.plans.featureMultipliers': 'Feature multipliers',
  'admin.identity.plans.cachedTokenWeight': 'Cached token weight (0-1)',
  'admin.identity.plans.pricingSave': 'Save pricing',
  'admin.identity.plans.pricingSaveSuccess': 'Pricing saved',
  'admin.identity.plans.pricingSaveFailed': 'Failed to save pricing',
  'admin.identity.plans.pricingHint': 'Use key "*" for the fallback multiplier; feature examples: chat, agent, search, image.',
  'admin.identity.plans.storageUnit': 'Unit',
  'admin.identity.plans.storageUnitBytes': 'B',
  'admin.identity.plans.storageUnitKB': 'KB',
  'admin.identity.plans.storageUnitMB': 'MB',
  'admin.identity.plans.storageUnitGB': 'GB',
  'admin.identity.plans.storageUnitTB': 'TB',
  'admin.identity.plans.modelsTierBasic': 'Basic',
  'admin.identity.plans.modelsTierStandard': 'Standard',
  'admin.identity.plans.modelsTierAdvanced': 'Advanced',
  'admin.identity.plans.modelsTierPremium': 'Premium',
  'admin.identity.plans.entitlementStorageBytes': 'Storage capacity',
  'admin.identity.plans.entitlementModelsTier': 'Model tier',
  'admin.identity.plans.entitlementSessionsConcurrent': 'Concurrent sessions',
  'admin.identity.plans.entitlementBotsMax': 'Maximum bots',
  'admin.identity.plans.entitlementMcpPlatformServersMax': 'Platform MCP servers',
  'admin.identity.plans.entitlementCreditsMonthly': 'Credits per period',
  'admin.identity.plans.entitlementCreditsSignupGrant': 'Signup bonus credits',
  'admin.identity.plans.entitlementCreditsSignupValidDays': 'Signup bonus valid days',
  'admin.identity.plans.entitlementCreditsPeriodDays': 'Fallback period days',
  'admin.identity.plans.entitlementCreditsTokenRate': 'Tokens per credit',
  'admin.identity.plans.builtin.free.name': 'Free',
  'admin.identity.plans.builtin.free.description': 'Basic use',
  'admin.identity.plans.builtin.pro.name': 'Pro',
  'admin.identity.plans.builtin.pro.description': 'For professional users',
  'admin.identity.plans.builtin.max.name': 'Max',
  'admin.identity.plans.builtin.max.description': 'For heavy workloads',
  'admin.identity.plans.builtin.ultra.name': 'Ultra',
  'admin.identity.plans.builtin.ultra.description': 'Highest limits for teams and power users',
  'admin.identity.plans.builtin.signup_gift.name': 'Signup Gift',
  'admin.identity.plans.builtin.signup_gift.description': 'Signup bonus: 2000 credits valid for 30 days',

  'admin.identity.export': 'Export',
  'admin.identity.import': 'Import',
  'admin.identity.export.done': 'Exported {count} rows',
  'admin.identity.export.empty': 'No rows to export',
  'admin.identity.export.currentPage': 'Current page',

  'admin.identity.batch.selected': '{count} selected',
  'admin.identity.batch.clear': 'Clear selection',
  'admin.identity.batch.selectAll': 'Select all rows on this page',
  'admin.identity.batch.selectRow': 'Select {name}',

  'admin.identity.import.template': 'Download template',
  'admin.identity.import.choose': 'Choose CSV',
  'admin.identity.import.headers': 'Columns',
  'admin.identity.import.emptyFile': 'The file has no data rows',
  'admin.identity.import.parseFailed': 'Unable to parse the CSV file',
  'admin.identity.import.invalidRows': '{count} rows need attention',
  'admin.identity.import.rowLabel': 'Row {index}',
  'admin.identity.import.validRows': '{count} rows are ready to import',
  'admin.identity.import.running': 'Importing...',
  'admin.identity.import.confirm': 'Import {count} rows',
  'admin.identity.import.success': 'Imported {count} rows',
  'admin.identity.import.partial': 'Imported {ok}, failed {failed}',
  'admin.identity.import.tooManyRows': 'Too many rows (max {max}); split the file and try again',

  'admin.identity.users.selectAll': 'Select all rows on this page',
  'admin.identity.users.detail': 'View details',
  'admin.identity.users.batchEnable': 'Enable selected',
  'admin.identity.users.batchDisable': 'Disable selected',
  'admin.identity.users.batchEnableTitle': 'Enable selected users',
  'admin.identity.users.batchEnableDescription': 'Enable {count} selected users?',
  'admin.identity.users.batchDisableTitle': 'Disable selected users',
  'admin.identity.users.batchDisableDescription':
    'Disable {count} selected users? They will not be able to sign in until re-enabled.',
  'admin.identity.users.batchDone': 'Updated {ok} users',
  'admin.identity.users.batchPartial': 'Updated {ok}, failed {failed}',
  'admin.identity.users.batchNoChange': 'The selected users are already in that state',
  'admin.identity.users.csvUsername': 'username',
  'admin.identity.users.csvEmail': 'email',
  'admin.identity.users.csvPhone': 'phone',
  'admin.identity.users.csvRole': 'role',
  'admin.identity.users.csvStatus': 'status',
  'admin.identity.users.csvCreatedAt': 'created_at',
  'admin.identity.users.csvPassword': 'initial_password',
  'admin.identity.users.importTitle': 'Import users',
  'admin.identity.users.importDescription':
    'Upload a CSV to create users. Each row needs a username, an initial password of at least 8 characters, and a phone number or email. Roles can only be user or admin.',
  'admin.identity.users.importInvalidRole': 'Role must be user or admin',
  'admin.identity.users.importPasswordTooShort': 'Password must be at least 8 characters',
  'admin.identity.users.importMissingContact': 'A phone number or email is required',
  'admin.identity.users.importDuplicateUsername': 'Duplicate username in this file',

  'admin.identity.userDetail.title': 'User details - {name}',
  'admin.identity.userDetail.description':
    'Read-only preview of platform identity, organization roles, effective permissions and entitlements.',
  'admin.identity.userDetail.username': 'Username',
  'admin.identity.userDetail.platformRole': 'Platform identity',
  'admin.identity.userDetail.email': 'Email',
  'admin.identity.userDetail.phone': 'Phone',
  'admin.identity.userDetail.scope': 'Preview scope',
  'admin.identity.userDetail.scopeAll': 'All organizations',
  'admin.identity.userDetail.platformScope': 'Platform',
  'admin.identity.userDetail.platformRoles': 'Platform roles',
  'admin.identity.userDetail.platformRolesSaved': 'Platform roles updated',
  'admin.identity.userDetail.roles': 'Roles',
  'admin.identity.userDetail.rolesEmpty': 'No role granted',
  'admin.identity.userDetail.permissions': 'Effective permissions ({count})',
  'admin.identity.userDetail.permissionsEmpty': 'No permission granted',
  'admin.identity.userDetail.entitlements': 'Effective entitlements',
  'admin.identity.userDetail.plan': 'Plan',
  'admin.identity.userDetail.planExempt': 'Plan-exempt',
  'admin.identity.userDetail.source': 'Source',
  'admin.identity.userDetail.entitlementsEmpty': 'No entitlement configured',
  'admin.identity.userDetail.loadFailed': 'Failed to load effective access',

  'admin.identity.org.pageSize': 'Per page',
  'admin.identity.org.batchArchive': 'Archive selected',
  'admin.identity.org.batchArchiveTitle': 'Archive selected organizations',
  'admin.identity.org.batchArchiveDescription':
    'Archive {count} selected organizations? Archived organizations stay visible but are marked inactive.',
  'admin.identity.org.batchArchiveDone': 'Archived {ok} organizations',
  'admin.identity.org.batchArchivePartial': 'Archived {ok}, failed {failed}',
  'admin.identity.org.batchNoActive': 'The selected organizations are already archived',
  'admin.identity.org.createdAt': 'Created',
  'admin.identity.org.csvStatus': 'status',
  'admin.identity.org.csvMemberCount': 'member_count',
  'admin.identity.org.detailHint': 'Organization details and members',
  'admin.identity.org.importTitle': 'Import organizations',
  'admin.identity.org.importDescription':
    'Upload a CSV to create organizations. Every row needs a unique slug, a name and an existing owner user ID.',
  'admin.identity.org.importInvalidSlug':
    'Slug must be 2-64 characters of lowercase letters, digits or hyphens',
  'admin.identity.org.importMissing': '{field} is required',
  'admin.identity.org.importDuplicateSlug': 'Duplicate slug in this file',

  'admin.identity.roles.searchPlaceholder': 'Search role name or key',
  'admin.identity.roles.scopeOrganizationOnly': 'Organization roles',
  'admin.identity.roles.scopePlatform': 'Platform roles',
  'admin.identity.roles.batchDelete': 'Delete selected',
  'admin.identity.roles.batchDeleteTitle': 'Delete selected roles',
  'admin.identity.roles.batchDeleteDescription':
    'Delete {count} selected roles? Built-in roles are skipped; roles still assigned to users will fail.',
  'admin.identity.roles.batchDeleteDone': 'Deleted {ok} roles',
  'admin.identity.roles.batchDeletePartial': 'Deleted {ok}, failed {failed}',
  'admin.identity.roles.importTitle': 'Import organization roles',
  'admin.identity.roles.importDescription':
    'Upload a CSV to create roles in the selected organization. Permissions are separated by "|" and must exist in the permission catalog.',
  'admin.identity.roles.importInvalidKey':
    'Role key must be 2-64 characters of lowercase letters, digits or hyphens',
  'admin.identity.roles.importUnknownPermission': 'Unknown permission code: {code}',
  'admin.identity.roles.importDuplicateKey': 'Duplicate role key in this file',
  'admin.identity.roles.csvAssignments': 'assignments',

  'admin.identity.permissions.categoryAll': 'All categories',
  'admin.identity.permissions.surfaceAll': 'All surfaces',
  'admin.identity.permissions.surface.admin': 'Platform admin',
  'admin.identity.permissions.surface.organization': 'Organization',
  'admin.identity.permissions.surface.business': 'Business resources',
  'admin.identity.permissions.surface.retired': 'Retired',
  'admin.identity.permissions.readonlyNote':
    'Permission codes are built-in action capabilities enforced by the backend and cannot be created or deleted. Use "Assign permissions" to grant them per role.',
  'admin.identity.permissions.assign': 'Assign permissions',
  'admin.identity.permissions.assignTitle': 'Assign permissions to a role',
  'admin.identity.permissions.assignDescription':
    'Pick an organization and a role, then check permission codes. Saving replaces all permissions of that role; organization system roles are read-only.',
  'admin.identity.permissions.assignOrg': 'Organization',
  'admin.identity.permissions.assignRole': 'Role',
  'admin.identity.permissions.saved': 'Permissions saved',
  'admin.identity.permissions.saveFailed': 'Failed to save permissions',
  'admin.identity.permissions.csvCode': 'code',
  'admin.identity.permissions.csvName': 'name',
  'admin.identity.permissions.csvCategory': 'category',
  'admin.identity.permissions.csvDescription': 'description',
} as const
