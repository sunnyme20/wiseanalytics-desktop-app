package main

import (
	"context"
	"fmt"

	"github.com/sunnyme20/wiseanlytics/pkg/app"
)

// App struct
type App struct {
	ctx     context.Context
	desktop *app.DesktopApp
}

// NewApp creates a new App application struct
func NewApp() *App {
	return &App{}
}

// startup is called when the app starts. The context is saved
// so we can call the runtime methods. It delegates all backend
// initialisation to the reusable DesktopApp from the backend module.
func (a *App) startup(ctx context.Context) {
	a.ctx = ctx

	da, err := app.InitDesktop()
	if err != nil {
		fmt.Printf("WiseTerminal: failed to initialise backend: %v\n", err)
		return
	}
	a.desktop = da
}

// shutdown is called when the app is shutting down.
func (a *App) shutdown(ctx context.Context) {
	if a.desktop != nil {
		a.desktop.Close()
	}
}

// ---------------------------------------------------------------------------
// Wails-bindable methods exposed to the frontend
// ---------------------------------------------------------------------------

// Greet returns a greeting for the given name.
func (a *App) Greet(name string) string {
	return fmt.Sprintf("Hello %s, welcome to WiseTerminal!", name)
}

// Login authenticates the user against the external auth API.
// Returns the token response on success, or an error description.
func (a *App) Login(username, password string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	resp, err := a.desktop.Login(username, password)
	if err != nil {
		return nil, err
	}

	// Refresh the cached user from the database
	user, err := a.desktop.LastUser()
	if err == nil {
		a.desktop.User = user
	}

	return map[string]interface{}{
		"access_token":  resp.AccessToken,
		"refresh_token": resp.RefreshToken,
		"token_type":    resp.TokenType,
	}, nil
}

// GetAppInfo returns basic application information.
func (a *App) GetAppInfo() map[string]string {
	if a.desktop == nil || a.desktop.Config == nil {
		return map[string]string{
			"name":    "WiseTerminal",
			"version": "unknown",
			"env":     "unknown",
		}
	}
	return map[string]string{
		"name":    a.desktop.Config.App.Name,
		"version": a.desktop.Config.App.Version,
		"env":     a.desktop.Config.App.Environment,
	}
}

// GetCurrentUser returns the last logged-in user as a map, or nil if none.
func (a *App) GetCurrentUser() map[string]interface{} {
	if a.desktop == nil || a.desktop.User == nil {
		return nil
	}
	return map[string]interface{}{
		"user_id":       a.desktop.User.UserId,
		"user_name":     a.desktop.User.UserName,
		"email":         a.desktop.User.Email,
		"access_token":  a.desktop.User.AccessToken,
		"refresh_token": a.desktop.User.RefreshToken,
		"created_at":    a.desktop.User.CreatedAt,
		"updated_at":    a.desktop.User.UpdatedAt,
	}
}

// GetConfigJSON returns the full application configuration as a JSON string.
func (a *App) GetConfigJSON() string {
	if a.desktop == nil || a.desktop.Config == nil {
		return "{}"
	}
	return a.desktop.ConfigJSON()
}

// GetDatabaseStatus returns a map of connection statuses.
func (a *App) GetDatabaseStatus() map[string]string {
	if a.desktop == nil {
		return map[string]string{"status": "not initialised"}
	}
	return a.desktop.DatabaseStatus()
}
