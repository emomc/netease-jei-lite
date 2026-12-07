# -*- coding: utf-8 -*-
from common.mod import Mod
import server.extraServerApi as serverApi
import client.extraClientApi as clientApi

def register(api, name, path):
    result = api.RegisterSystem('RecipeViewer', name, path)
    if result is None and api.GetSystem('RecipeViewer', name) is None:
        raise RuntimeError('RecipeViewer system registration failed: ' + name)

@Mod.Binding(name='RecipeViewer', version='0.1.35')
class RecipeViewerMod(object):
    @Mod.InitServer()
    def ServerInit(self):
        import RecipeViewer.serverSystem
        register(serverApi, 'ServerSystem', 'RecipeViewer.serverSystem.ServerSystem')

    @Mod.DestroyServer()
    def ServerDestroy(self):
        pass

    @Mod.InitClient()
    def ClientInit(self):
        import RecipeViewer.clientSystem
        register(clientApi, 'ClientSystem', 'RecipeViewer.clientSystem.ClientSystem')

    @Mod.DestroyClient()
    def ClientDestroy(self):
        pass
