# Theme

Colours and typography live on `White Label Settings` under the
**Theme** sections. Saving the form writes a payload that the client
turns into CSS variables on `:root`. The server-side middleware also
embeds an inline `<style>` block into SPA responses so first paint
matches the configured theme.

## Variables

The form fields map to `--wl-*` variables. The variables are also
aliased onto the matching Frappe / Bootstrap variables so component
styles that use those names pick up the change.

```css
:root {
  --wl-primary:        /* Primary Color       */;
  --wl-text:           /* Text Color          */;
  --wl-link:           /* Link Color          */;
  --wl-bg:             /* Background          */;
  --wl-surface:        /* Surface             */;
  --wl-border:         /* Border              */;
  --wl-muted:          /* Muted Text          */;
  --wl-navbar-bg:      /* Navbar Background   */;
  --wl-navbar-text:    /* Navbar Text         */;
  --wl-sidebar-bg:     /* Sidebar Background  */;
  --wl-sidebar-text:   /* Sidebar Text        */;
  --wl-success:        /* Success             */;
  --wl-warning:        /* Warning             */;
  --wl-danger:         /* Danger              */;
  --wl-info:           /* Info                */;
  --wl-font-body:      /* Body Font Stack     */;
  --wl-font-heading:   /* Heading Font Stack  */;
  --wl-font-mono:      /* Monospace Stack     */;
  --wl-font-size:      /* Base Font Size      */;
  --wl-heading-weight: /* Heading Weight      */;
  --wl-radius:         /* Border Radius       */;
  --wl-shadow:         /* Card Shadow         */;
  --wl-navbar-height:  /* Navbar Height       */;
  --wl-sidebar-width:  /* Sidebar Width       */;
}
```

## Using a custom font

1. Set **Font Import URL** to a stylesheet that registers the font.
   For Google Fonts, copy the standard
   `https://fonts.googleapis.com/css2?family=...` URL.
2. Set **Body Font Stack** to something that starts with the family
   you imported, with sane fallbacks. For example:
   `Inter, system-ui, -apple-system, sans-serif`.
3. Save. The bundle injects a `<link rel="stylesheet">` for the import
   URL and updates the CSS variable.

## Free-form variables

For tokens not on the form, use **Extra CSS Variables**:

```css
--my-accent: #ff5e3a;
--my-spacing: 1.25rem;
```

These are appended to `:root` verbatim.

## Custom CSS

For component-level rules that don't fit a variable, use **Custom CSS**
on the same form. Anything you put there is injected globally on every
surface (Desk, portal, SPAs).

## Recipes

### Soft brand on a light background

```
Primary Color:    #2563eb
Link Color:       #1d4ed8
Background:       #f8fafc
Surface:          #ffffff
Border:           #e2e8f0
Border Radius:    8px
Card Shadow:      0 1px 3px rgba(15, 23, 42, 0.08)
Body Font Stack:  Inter, system-ui, sans-serif
```

### Dark navbar, light body

```
Navbar Background: #0f172a
Navbar Text:       #e2e8f0
Sidebar Background:#ffffff
Sidebar Text:      #0f172a
Primary Color:     #f59e0b
```

### Compact density

```
Base Font Size:  13px
Navbar Height:   44px
Sidebar Width:   208px
Border Radius:   4px
```
